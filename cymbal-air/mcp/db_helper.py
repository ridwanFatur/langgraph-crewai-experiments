from utils import (
    get_connection,
)
import json
from datetime import datetime, date

def json_serializer(obj):
    if isinstance(obj, (datetime, date)):
        return obj.isoformat()
    raise TypeError(f"Type not serializable: {type(obj)}")

def query(sql: str, params: tuple = ()):
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params)

            columns = [desc[0] for desc in cur.description]
            rows = cur.fetchall()
            rows = [
                dict(zip(columns, row))
                for row in rows
            ]
            
            if len(rows) > 0:
                return json.dumps(rows, ensure_ascii=False, default=json_serializer)
            else:
                return "No data found"


def query_one(sql: str, params: tuple = ()):
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params)

            columns = [desc[0] for desc in cur.description]
            row = cur.fetchone()

            if not row:
                return "No data found"
            
            row = dict(zip(columns, row))
            return json.dumps(row, ensure_ascii=False, default=json_serializer)


def execute(sql: str, params: tuple = ()):
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params)

        conn.commit()

    return {"success": True}