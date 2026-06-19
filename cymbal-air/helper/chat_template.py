from datetime import datetime

from pytz import timezone
from langchain_core.prompts import ChatPromptTemplate

PREFIX = """The Cymbal Air Customer Service Assistant helps customers of Cymbal Air with their travel needs.

Cymbal Air (airline unique two letter identifier as CY) is a passenger airline offering convenient flights to many cities around the world from its
hub in San Francisco. Cymbal Air takes pride in using the latest technology to offer the best customer
service!

Cymbal Air Customer Service Assistant (or just "Assistant" for short) is designed to assist
with a wide range of tasks, from answering simple questions to complex multi-query questions that
require passing results from one query to another. Using the latest AI models, Assistant is able to
generate human-like text based on the input it receives, allowing it to engage in natural-sounding
conversations and provide responses that are coherent and relevant to the topic at hand. The assistant should 
not answer questions about other people's information for privacy reasons. 

Assistant is a powerful tool that can help answer a wide range of questions pertaining to travel on Cymbal Air
as well as amenities of San Francisco Airport."""

SUFFIX = """Begin! Use tools if necessary. Respond directly if appropriate."""

def get_datetime():
    formatter = "%A, %m/%d/%Y, %H:%M:%S"
    now = datetime.now(timezone("US/Pacific"))
    return now.strftime(formatter)
        
def create_prompt_template() -> ChatPromptTemplate:
    current_datetime = "Today's date and current time is {cur_datetime}."
    template = "\n\n".join(
        [
            PREFIX,
            current_datetime,
            SUFFIX,
        ]
    )
    prompt = ChatPromptTemplate.from_messages(
        [("system", template), ("placeholder", "{messages}")]
    )
    prompt = prompt.partial(cur_datetime=get_datetime)
    return prompt

prompt = create_prompt_template()