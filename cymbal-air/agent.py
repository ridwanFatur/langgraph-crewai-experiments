import os
import json
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional, Sequence, Annotated, Literal, TypedDict
from dotenv import load_dotenv
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, ToolCall, ToolMessage
from langchain_core.runnables import RunnableConfig, RunnableLambda
from langgraph.graph import END, StateGraph
from langgraph.graph.message import add_messages

from langchain_mcp_adapters.client import MultiServerMCPClient
import jwt
from helper.chat_template import prompt
from typing import Optional
import uuid
load_dotenv(override=True)

# Environment
SECRET_KEY = os.environ["SECRET_KEY"]
ALGORITHM = os.environ["ALGORITHM"]

# Utils
def get_config(
    token: Optional[str] = None,
    thread_id: str = "default-thread-id",
):
    config = {
        "configurable": {
    		"thread_id": thread_id,
    		"checkpoint_ns": "",
            "token": token,
        }
    }
    return config    

def create_token(user_id: str, email: str, name: str) -> str:
    payload = {
        "user_id": user_id,
        "email": email,
        "name": name,
        "exp": datetime.now(timezone.utc) + timedelta(hours=10),
    }
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)

## Langgraph

# Constants
AUTH_TOOLS = ["insert_ticket", "list_tickets"]
NEED_CONFIRMATION_TOOLS = ["insert_ticket"]

# States
class UserState(TypedDict):
    """
    State with messages for each session/user.
    """
    messages: Annotated[Sequence[BaseMessage], add_messages]
    
async def get_tools(token: Optional[str] = None):
    headers = {}
    if token:
        headers["Authorization"] = f"Bearer {token}"
        
    client = MultiServerMCPClient(
        {
            "db_tools": {
                "transport": "sse",
                "url": "http://127.0.0.1:8150/sse",
                "headers": headers if headers else None,
            }
        }
    )
    tools = await client.get_tools()
    tool_map = {tool.name: tool for tool in tools}
    return tools, tool_map

def format_tool_output(output: list) -> str:
	if not output:
		return ""
	texts = []
	for item in output:
		if isinstance(item, dict) and "text" in item:
			text = item["text"]
			if text:
				texts.append(text)
	return "".join(texts)
      
async def create_graph(
    checkpointer,
    model,
):
    # Models
    tools, _ = await get_tools()
    model_with_tools = model.bind_tools(tools)
    model_runnable = prompt | model_with_tools

    # Node Names
    AGENT_NODE = "agent"
    TOOL_NODE = "tools"
    BOOKING_VALIDATION_NODE = "booking_validation"
    INSERT_TICKET_NODE = "insert_ticket"
    REQUEST_LOGIN_NODE = "request_login"

    # Node Utils   
    async def call_model(messages, config):
        res = await model_runnable.ainvoke({"messages": messages}, config)
        return res

    async def call_tools(last_message, config):       
        if not hasattr(last_message, "tool_calls"):
            return []
            
        tool_messages = []
        token = config["configurable"].get("token")
        tools, _ = await get_tools(token)
    
        for tool_call in last_message.tool_calls:
            tool_name = tool_call["name"]
            selected_tool = next((t for t in tools if t.name == tool_name), None)
            
            if not selected_tool:
                output = f"Error: Tool '{tool_name}' not found."
            else:
                try:
                    output = await selected_tool.ainvoke(tool_call["args"])
                except Exception as e:
                    output = f"Error executing tool {tool_name}: {e}"
            formatted_output = format_tool_output(output)
            
            tool_messages.append(
                ToolMessage(
                    name=selected_tool.name,
                    content=formatted_output,
                    tool_call_id=tool_call["id"],
                )
            ) 
    
        return tool_messages

    # Nodes and Edges
    async def agent_node(state: UserState, config: RunnableConfig):
        messages = state["messages"]
        res = await call_model(messages, config)
        return {"messages": [res]}

    async def tool_node(state: UserState, config: RunnableConfig):
        last_message = state["messages"][-1]
        tool_messages = await call_tools(last_message, config)
        return {"messages": tool_messages}
    
    def request_login_node(_: UserState):
        return {
            "messages": [
                AIMessage(
                    content="This action requires you to be signed in. Please log in and then try again."
                )
            ]
        }

    async def booking_validation_node(state: UserState, config):
        messages = state["messages"]
        last_message = messages[-1] 
        
        token = config["configurable"].get("token")
        _, tool_map = await get_tools(token)
        
        if hasattr(last_message, "tool_calls") and len(last_message.tool_calls) > 0:
            tool_call = last_message.tool_calls[0]
            validate_ticket = tool_map["validate_ticket"]
            
            flight_info = await validate_ticket.ainvoke(tool_call.get("args"))
            flight_info = format_tool_output(flight_info)
            flight_info = json.loads(flight_info)
            
            new_message = AIMessage(
                content="Please confirm if you would like to book the ticket.",
                tool_calls=[
                    ToolCall(
                        id=str(uuid.uuid4()),
                        name=tool_call.get("name"),
                        args=flight_info,
                    )
                ],
                additional_kwargs={"confirmation": True},
            )
            return {"messages": [new_message]}            
            
    def booking_should_continue(state: UserState) -> Literal["continue", "agent"]:  
        messages = state["messages"]
        last_message = messages[-1]
        
        if hasattr(last_message, "tool_calls") and len(last_message.tool_calls) > 0:
            return "continue"
        return "agent"
        
    async def insert_ticket_node(state: UserState, config: RunnableConfig):
        messages = state["messages"]
        last_message = messages[-1]
        token = config["configurable"].get("token")
        
        _, tool_map = await get_tools(token)
        if hasattr(last_message, "tool_calls") and len(last_message.tool_calls) > 0:
            tool_call = last_message.tool_calls[0]
            tool_args = tool_call.get("args")
            
            insert_ticket = tool_map["insert_ticket"]

            output = await insert_ticket.ainvoke(tool_args)
            human_message = HumanMessage(content="Looks good to me. Book it!")
            ai_message = AIMessage(
                content=(
                    "Your flight has been successfully booked."
                    if output == "null"
                    else output
                )
            )

            return {"messages": [human_message, ai_message]}            
            
    def agent_should_continue(
        state: UserState, config: RunnableConfig
    ) -> Literal["booking_validation", "continue", "request_login" , "end"]:
        messages = state["messages"]
        last_message = messages[-1]
    
        if not hasattr(last_message, "tool_calls") or len(last_message.tool_calls) == 0:
            return "end"
            
        for tool_call in last_message.tool_calls:
            if tool_call["name"] in AUTH_TOOLS:
                if config["configurable"].get("token") is None:
                    return "request_login"
            if tool_call["name"] in NEED_CONFIRMATION_TOOLS:
                if tool_call["name"] == "insert_ticket":
                    return "booking_validation"
    
        return "continue"

    # Langgraph Nodes
    llm_graph = StateGraph(UserState)
    llm_graph.add_node(AGENT_NODE, RunnableLambda(agent_node))
    llm_graph.add_node(TOOL_NODE, tool_node)
    llm_graph.add_node(BOOKING_VALIDATION_NODE, RunnableLambda(booking_validation_node))
    llm_graph.add_node(INSERT_TICKET_NODE, RunnableLambda(insert_ticket_node))
    llm_graph.add_node(REQUEST_LOGIN_NODE, request_login_node)

    # Langgraph Edges
    llm_graph.set_entry_point(AGENT_NODE)

    llm_graph.add_conditional_edges(
        AGENT_NODE,
        agent_should_continue,
        {
            "continue": TOOL_NODE,
            "request_login": REQUEST_LOGIN_NODE,
            "booking_validation": BOOKING_VALIDATION_NODE,
            "end": END,
        },
    )
    llm_graph.add_edge(TOOL_NODE, AGENT_NODE)
    llm_graph.add_conditional_edges(
        BOOKING_VALIDATION_NODE,
        booking_should_continue,
        {
            "continue": INSERT_TICKET_NODE, 
            "agent": AGENT_NODE
        },
    )    
    llm_graph.add_edge(INSERT_TICKET_NODE, END)
    llm_graph.add_edge(REQUEST_LOGIN_NODE, END)

    langgraph_app = llm_graph.compile(
        checkpointer=checkpointer, 
        debug=False, 
        interrupt_after=["booking_validation"]
    )
    return langgraph_app