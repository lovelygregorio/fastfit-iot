# cloudinary helper for fastfit iot
import os
import cloudinary
import cloudinary.uploader

def init_cloudinary():
    # load cloudinary config from environment variables
    cloudinary.config(
        cloud_name=os.getenv("CLOUDINARY_CLOUD_NAME"),
        api_key=os.getenv("CLOUDINARY_API_KEY"),
        api_secret=os.getenv("CLOUDINARY_API_SECRET"),
        secure=True
    )

def upload_image(local_path: str, folder: str = "iot-application/progress"):
    # uploads a local file to cloudinary
    # returns: (secure_url, public_id)
    init_cloudinary()

    result = cloudinary.uploader.upload(
        local_path,
        folder=folder,
        resource_type="image",
        use_filename=True,
        unique_filename=True
    )

    return result["secure_url"], result["public_id"]


def delete_image(public_id: str):
    # deletes an image from cloudinary using public_id
    # returns cloudinary response dict
    init_cloudinary()
    return cloudinary.uploader.destroy(public_id, resource_type="image")
