import os
import psycopg
from fastapi import HTTPException
from fastapi import FastAPI

app = FastAPI(
    title="AI Dev Sandbox API",
    description="AI Dev Sandbox Factoryで生成したWeb API",
    version="1.0.0"
)


@app.get("/")
def root():
    return {
        "message": "Hello AI Dev Sandbox Factory",
        "status": "running"
    }


@app.get("/health")
def health():
    return {
        "status": "healthy"
    }


@app.get("/info")
def info():
    return {
        "application": "AI Dev Sandbox API",
        "framework": "FastAPI",
        "environment": "Docker"
    }

@app.get("/db-check")
def db_check():

    try:
        with psycopg.connect(
            host=os.getenv("DB_HOST", "postgres"),
            port=5432,
            dbname=os.getenv("DB_NAME", "sandbox_db"),
            user=os.getenv("DB_USER", "sandbox_user"),
            password=os.getenv("DB_PASSWORD")
        ) as conn:

            with conn.cursor() as cur:
                cur.execute("SELECT current_database(), version();")
                result = cur.fetchone()

        return {
            "status": "connected",
            "database": result[0],
            "postgres_version": result[1]
        }

    except Exception:
        raise HTTPException(
            status_code=503,
            detail="PostgreSQL connection failed"
        )
