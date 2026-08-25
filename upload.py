import os
import pickle
from google_auth_oauthlib.flow import InstalledAppFlow
from google.auth.transport.requests import Request
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]

def get_authenticated_service():
    credentials = None
    # token.pickle stores the user's access & refresh tokens
    if os.path.exists("token.pickle"):
        with open("token.pickle", "rb") as token:
            credentials = pickle.load(token)

    # If there are no valid credentials available, let the user log in.
    if not credentials or not credentials.valid:
        if credentials and credentials.expired and credentials.refresh_token:
            credentials.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file("client_secret.json", SCOPES)
            credentials = flow.run_local_server(port=0)
        
        with open("token.pickle", "wb") as token:
            pickle.dump(credentials, token)

    return build("youtube", "v3", credentials=credentials)

def upload_video(file_path, title, description, tags=None, privacy="unlisted"):
    youtube = get_authenticated_service()
    
    request_body = {
        "snippet": {
            "title": title,
            "description": description,
            "tags": tags or [],
            "categoryId": "28"  # 28 = Science & Technology (22 = People & Blogs)
        },
        "status": {
            "privacyStatus": privacy  # "unlisted", "private", or "public"
        }
    }

    media = MediaFileUpload(file_path, chunksize=-1, resumable=True)
    request = youtube.videos().insert(
        part="snippet,status",
        body=request_body,
        media_body=media
    )

    print(f"Uploading {file_path}...")
    response = request.execute()
    print(f"Upload complete! Video ID: {response['id']}")
    print(f"Watch URL: https://youtu.be/{response['id']}")

if __name__ == "__main__":
    # Test run: replace with your exported video filename
    upload_video(
        file_path="final_video.mp4",
        title="My First Automated Video #shorts",
        description="Created and uploaded using Python automation.",
        tags=["shorts", "automation", "tech"],
        privacy="unlisted"
    )