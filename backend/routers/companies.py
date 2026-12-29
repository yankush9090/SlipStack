from fastapi import APIRouter

router = APIRouter(prefix="/api/companies", tags=["companies"])

@router.get("/")
async def get_companies():
    return {"message": "List of companies"}

@router.post("/")
async def create_company():
    return {"message": "Create a new company"}
