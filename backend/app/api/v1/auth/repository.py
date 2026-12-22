from datetime import UTC, datetime

from app.repositories.base import BaseRepository


class UserRepository(BaseRepository):
    collection_name = "users"
    indexes = (
        {"keys": {"email": 1}, "unique": True, "name": "uniq_email"},
        {"keys": {"username": 1}, "unique": True, "name": "uniq_username"},
        {"keys": {"email": 1, "is_verified": 1}, "name": "idx_email_is_verified"},
    )

    async def create_user(self, username: str, email: str, password_hash: str):
        """
        Create a verified user;
        returns inserted id;
        """
        now = datetime.now(UTC)

        result = await self.async_collection.insert_one(
            {
                "username": username,
                "email": email,
                "password_hash": password_hash,
                "is_verified": True,
                "profile": None,
                "credential_version": 1,
                "created_at": now,
                "updated_at": now,
            }
        )

        return str(result.inserted_id)

    async def exists_by_email(self, email: str):
        """Check whether a user is registered with this email"""
        user = await self.async_collection.find_one(
            {"email": email}, projection={"_id": 1}
        )
        return user is not None
