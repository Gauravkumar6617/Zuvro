from fastapi import FastAPI , Depends
from .core.database import get_db
from sqlalchemy import text
from sqlalchemy.orm import Session
from .router.authRouter import router

app=FastAPI(title="Zuvro auth")
app.include_router(router)

@app.get("/health")
def check_db_health(db:Session=Depends(get_db)):
    schema=db.execute(text("SELECT schema_name FROM information_schema.schemata WHERE schema_name = 'auth_service'")).scalar()
    return{
        "service":"auth",
        "db":"connected",
        "schema_found":schema =="auth_service",
    }
