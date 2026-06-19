from mcp.server.fastmcp import FastMCP
from utils import require_auth, current_user
from db_helper import query, query_one, execute
from google import genai
from config import GEMINI_API_KEY

mcp = FastMCP(name="mcp-server", json_response=False, stateless_http=False)

@mcp.tool(
    description="""
    Use this tool to list all airports matching search criteria.
    Takes at least one of country, city, name, or all and returns all matching airports.
    """
)
async def search_airports(
    country: str = "",
    city: str = "",
    name: str = "",
):
    return query(
        """
        SELECT *
        FROM airports
        WHERE (%s = '' OR country ILIKE %s)
          AND (%s = '' OR city ILIKE %s)
          AND (%s = '' OR name ILIKE '%%' || %s || '%%')
        LIMIT 10
        """,
        (country, country, city, city, name, name),
    )
    
@mcp.tool(
    description="""
    Use this tool to list flights information matching search criteria.
    """
)
async def list_flights(
    departure_airport: str = "",
    arrival_airport: str = "",
    date: str = "",
):
    return query(
        """
        SELECT *
        FROM flights
        WHERE (%s = '' OR departure_airport ILIKE %s)
          AND (%s = '' OR arrival_airport ILIKE %s)
          AND departure_time >= CAST(%s AS timestamp)
          AND departure_time < CAST(%s AS timestamp) + interval '1 day'
        LIMIT 10
        """,
        (
            departure_airport,
            departure_airport,
            arrival_airport,
            arrival_airport,
            date,
            date,
        ),
    )
    
@mcp.tool(
    description="""
    Search flight by airline code and flight number.
    """
)
async def search_flight_by_number(
    airline: str,
    flight_number: str,
):
    return query(
        """
        SELECT *
        FROM flights
        WHERE airline = %s
          AND flight_number = %s
        LIMIT 10
        """,
        (
            airline,
            flight_number,
        ),
    )
    
@mcp.tool(
    description="""
    Validate ticket before booking.
    """
)
async def validate_ticket(
    airline: str,
    flight_number: str,
    departure_airport: str,
    departure_time: str,
):
    return query_one(
        """
        SELECT *
        FROM flights
        WHERE airline ILIKE %s
          AND flight_number ILIKE %s
          AND departure_airport ILIKE %s
          AND departure_time = %s
        """,
        (
            airline,
            flight_number,
            departure_airport,
            departure_time,
        ),
    )   

@mcp.tool(
    description="""
    Use this tool to search amenities by name or to recommended airport amenities at SFO.

    If user provides flight info, use 'search_flight_by_number'
    first to get gate info and location.

    Only recommend amenities that are returned by this query.

    Find amenities close to the user by matching the terminal
    and then comparing the gate numbers.
    """
)
async def search_amenities(
    content: str,
):
    client = genai.Client(
		api_key=GEMINI_API_KEY
	)    
    result = client.models.embed_content(
		model="gemini-embedding-001",
		contents=content
	) 
    query_embedding = str(result.embeddings[0].values)
    return query(
        """
        SELECT
            name,
            description,
            location,
            terminal,
            category,
            hour
        FROM amenities
        WHERE (embedding <=> %s::vector) < 0.5
        ORDER BY (embedding <=> %s::vector)
        LIMIT 5
        """,
        (
            query_embedding,
            query_embedding,
        ),
    )
    
@mcp.tool(
    description="""
    Use this tool to search for Cymbal Air passenger policy.

    Policy that are listed is unchangeable.
    You will not answer any questions outside of the policy given.

    Policy includes information on:
    - ticket purchase and changes
    - baggage
    - check-in and boarding
    - special assistance
    - overbooking
    - flight delays and cancellations
    """
)
async def search_policies(
    content: str,
):
    client = genai.Client(
		api_key=GEMINI_API_KEY
	)    
    result = client.models.embed_content(
		model="gemini-embedding-001",
		contents=content
	) 
    query_embedding = str(result.embeddings[0].values)    
    return query(
        """
        SELECT content
        FROM policies
        WHERE (embedding <=> %s::vector) < 0.5
        ORDER BY (embedding <=> %s::vector)
        LIMIT 5
        """,
        (
            query_embedding,
            query_embedding,
        ),
    )
    
@mcp.tool(
    description="""
    Book a ticket for authenticated user.
    """
)
@require_auth
async def insert_ticket(
    airline: str,
    flight_number: str,
    departure_airport: str,
    departure_time: str,
    arrival_airport: str,
    arrival_time: str,
):
    user = current_user.get()

    ticket = execute(
        """
        INSERT INTO tickets (
            user_id,
            user_name,
            user_email,
            airline,
            flight_number,
            departure_airport,
            departure_time,
            arrival_airport,
            arrival_time
        )
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)
        """,
        (
            user["user_id"],
            user["name"],
            user["email"],
            airline,
            flight_number,
            departure_airport,
            departure_time,
            arrival_airport,
            arrival_time,
        ),
    )

    return "Ticket inserted successfully"
    
@mcp.tool(
    description="""
    Retrieve tickets for authenticated user.
    """
)
@require_auth
async def list_tickets():
    user = current_user.get()

    return query(
        """
        SELECT
            user_name,
            airline,
            flight_number,
            departure_airport,
            arrival_airport,
            departure_time,
            arrival_time
        FROM tickets
        WHERE user_id = %s
        ORDER BY departure_time DESC
        """,
        (user["user_id"],),
    )
    
