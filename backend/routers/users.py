from fastapi import APIRouter

router = APIRouter(prefix="/api/users", tags=["users"])

@router.get("/me")
async def get_current_user():
    return {"message": "Current user profile"}

@router.put("/profile")
async def update_profile():
    return {"message": "Update user profile"}
