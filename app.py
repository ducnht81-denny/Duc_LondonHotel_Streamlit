#Import libraries
import streamlit as st
import openpyxl
import pandas as pd 
import openai
#Libraries for Data Visualization:
import matplotlib.pyplot as plt
import seaborn as sns

#Initialize OpenAI Client:
client = openai.OpenAI(api_key=st.secrets["OPENAI_API_KEY"])

#Session state initialization:
if "messages" not in st.session_state:
    st.session_state.messages = []
if "df" not in st.session_state:
    st.session_state.df = None 
if "data_summary" not in st.session_state:
    st.session_state.data_summary = None

#Write title
st.title("Upload and Preview Data")

#Write description
st.write("Upload two hotel data files, merge on `Hotel ID`, and preview.")

#Sidebar for file upload
with st.sidebar:

    #Add file upload widget for revenue and expenses file
    rev_exp_file = st.file_uploader("Upload Revenue and Expenses (xlsx)", type="xlsx")

    #Add file upload widget for location file
    loc_file = st.file_uploader("Upload Location (xlsx)", type= "xlsx")

    #Check if both files have been uploaded
    if rev_exp_file and loc_file: #Nếu đã tồn tại
        #Display a spinner while files are being processed 
        with st.spinner("Reading and merging files..."):
            #Read in revenue and expenses file
            df_rev_exp = pd.read_excel(rev_exp_file)
            #Read in location file
            df_loc = pd.read_excel(loc_file) 
            #Merge file on 'Hotel ID'
            df = (
                df_rev_exp.merge(df_loc, on='Hotel ID', how="left")
            )

            #Display success message when files are merged
            st.success("Files merged successfully!") 
            #Add subheader for merged data preview
            st.subheader("Merged Data Preview")
            #Display first 10 rows or merged data
            st.dataframe(df.head(10))

            #Cache computations that return data
            @st.cache_data # Gọi cache đã lưu của Streamlit session

            #Create DataFrame to CSV conversion function
            def convert_df(df):
                return df.to_csv(index = False).encode('utf-8') #encode mặc định

            #Convert merged dataframe to CSV for download:
            csv = convert_df(df) 
            try:
                st.session_state.df = df
    
                #Create data summary for token optimization:
                st.session_state.data_summary = {
                    "shape": df.shape,
                    "columns": df.columns.tolist(),
                    "dtypes": df.dtypes.to_dict(),
                    "sample": df.head(3).to_dict(),
                    "stats": df.describe().to_dict() if not df.empty else {}
                }
            
                st.success(f"Loaded {df.shape[0]} rows x {df.shape[1]} columns.")
    
                #Basic stats
                with st.expander("Data Summary"):
                    col1, col2 = st.columns(2)
                    with col1:
                        st.metric("Total Rows", df.shape[0])
                        st.metric("Total Columns", df.shape[1])
    
                    with col2:
                        st.metric("Memory Usage", f"{df.memory_usage().sum()/ 1024:.1f} KB")
                        st.metric("Missing Values:", df.isnull().sum().sum())
            except Exception as e:
                st.error(f"Error reading file: {str(e)}")
                st.info("Please make sure your file is a valid CSV format.")

            #Add download button to allow users to download merged data as CSV file
            st.download_button(
                "Download Full Merged Data as CSV",
                data=csv,
                file_name='merged_hotel_data.csv',
                mime='text/csv' #định dạng xuất ra là CSV
            )
    else:
        st.info("Please upload the two files to proceed.")

#Main chat interface
if st.session_state.df is not None:
    #Display chat history:
    for msg in st.session_state.messages:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])

    #Chat input 
    user_input = st.chat_input("Ask a question about your data")

    if user_input:
        #Add user message to history
        st.session_state.messages.append({"role": "user", "content": user_input})
        #Display user message
        with st.chat_message("user"):
            st.markdown(user_input)

        #Prepare data context with token optimization:
        df = st.session_state.df #Gán ngược lại DF của session vào biến df
        if len(df) > 100:
            data_context = f"""
            Dataset shape: {st.session_state.data_summary['shape']}
            Columns: {', '.join(st.session_state.data_summary['columns'])}
            Data types: {st.session_state.data_summary['dtypes']}
            Sample rows: {st.session_state.data_summary['sample']}
            Basic statistics: {st.session_state.data_summary['stats']}
            """
        else:
            data_context = f"""
            Full dataset:
            {df.to_string()}
            """

        #System prompt:
        system_prompt = f"""
        You are a helpful data analyst assistant specialized in Hospitality
        
        The user has uploaded a CSV file with the following information:
        {data_context}

        The data is loaded in a pandas DataFrame called `df`.

        Guidelines:
        - Answer the user's question clearly and concisely
        - If the question requires analysis, write Python code using pandas, matplotlib, or seaborn
        - For visualization, always use plt.figure() before plotting and include plt.tight_layout()
        - Always validate data before operations (check for nulls, data types, etc.)
        - If you can't answer due to data limitations, explain why
        - Keep responses focused on the data and questions asked
        - Summarize your findings, insights, and any relevant statistics or visual trends.
        - Focus on delivering the results and what they mean, not on how to get them.
        - If a chart or visualization would help, display the chart in the response using matplotlib or seaborn.
        - If a user asks for a specific visualization, display the chart in the response using matplotlib or seaborn.
        
        When writing code:
        - Import statements are already done (pandas as pd, matplotlib.pyplot as plt, seaborn as sns)
        - The dataframe is available as 'df'
        - For plots, use plt.figure(figsize=(10, 6)) for better display
        - Always add titles and labels to plots
        """
        
        #Generate response:
        with st.chat_message("assistant"):
            with st.spinner("Analyzing your data..."):
                try:
                    response = client.chat.completions.create(
                        model = 'gpt-6-luna',
                        messages= [
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": user_input}
                        ],
                        max_completion_tokens= 1500 #kết quả dưới 1500 từ
                    )
                    reply = response.choices[0].message.content
                    st.markdown(reply)

                    #Try to execute any code in the response
                    if "```python" in reply: #Nếu tồn tại code Python trong response
                        code_blocks = reply.split("```python")
                        for i in range(1, len(code_blocks)):
                            code = code_blocks[i].split("```")[0] #tách lấy phần ruột của code Streamlit model AI:
                            try:
                                # Create figure for potential plots
                                plt.figure(figsize=(10,6)) #figure (hình ảnh) size

                                #Execute code in controlled environment
                                exec_globals = {
                                    "df": df,
                                    "pd": pd,
                                    "plt": plt,
                                    "sns": sns,
                                    "st": st
                                }

                                exec(code.strip(), exec_globals) #Thực thi RUỘT code python, vs biến định nghĩa

                                #Display plot if created
                                fig = plt.gcf()
                                if fig.get_axes(): #Tạo trục tung và trục hoành
                                    st.pyplot(fig) 
                                plt.close()

                            except Exception as e:
                                st.error(f"Error executing code: {str(e)}")
                                st.code(code, language="python") #Báo cho người dùng ngôn ngữ phải là Python
                                st.info("You can copy and modify this code to fix the error.")

                    # Save assistant response to history
                    st.session_state.messages.append({"role": "assistant", "content": reply})
                except Exception as e:
                    st.error(f"Error generating response: {str(e)}")
                    st.info("Please try again or rephrase your question.")
    else:
        #No data uploaded state:
        col1, col2, col3 = st.columns([1,2,1])
        with col2:
            st.info("Please upload a CSV file to start!")
            #Example questions:
            st.markdown("### Example questions you can ask: ")
            st.markdown("""
            - What are the main trends in my data?
            - Show me a correlation matrix
            - Create a bar chart of the top 10 profit by country
            - What's the average revenue by month?
            - Are there any outliers in the numeric columns?
            - Show me the code to clean data?
            """)