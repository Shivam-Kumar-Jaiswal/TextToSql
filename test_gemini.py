from dotenv import load_dotenv
#from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_groq import ChatGroq
load_dotenv()  # reads your API key from .env

llm = ChatGroq(model="openai/gpt-oss-120b", temperature=0)
print(llm.invoke("Say hello in one short sentence.").content)