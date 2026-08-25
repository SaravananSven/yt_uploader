import os
import time
from moviepy import VideoFileClip, concatenate_videoclips
from google import genai
from google.genai import types

# Import the YouTube uploader function from your existing upload.py
from upload import upload_video

# 1. Set your Gemini API Key
GEMINI_API_KEY = "YOUR_GEMINI_API_KEY"  # Get free from https://aistudio.google.com
client = genai.Client(api_key=GEMINI_API_KEY)

def generate_video_prompts_and_seo(script_text):
    """Uses Gemini to split your script into two 8-sec visual prompts & SEO metadata."""
    prompt = f"""
    You are a YouTube Shorts director. Given this script:
    "{script_text}"

    Output EXACTLY in this format (no extra text):
    PROMPT 1: <Detailed visual prompt for the first 8-second clip>
    PROMPT 2: <Detailed visual prompt for the second 8-second clip>
    TITLE: <Catchy YouTube Shorts title under 60 chars with #shorts>
    DESCRIPTION: <Short SEO description and tags>
    """
    response = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=prompt
    )
    return response.text

def generate_veo_clip(prompt_text, output_filename):
    """Calls Google's video generation model (Veo) to render an 8-second clip."""
    print(f"Generating clip for: {prompt_text[:50]}...")
    operation = client.models.generate_videos(
        model="veo-2.0-generate-001",
        prompt=prompt_text,
        config=types.GenerateVideosConfig(
            aspect_ratio="9:16",  # Vertical for Shorts/Reels
            duration_seconds=8
        )
    )
    
    # Wait for the video generation to complete
    while not operation.done:
        print("Rendering video on Google Cloud... (checking in 10s)")
        time.sleep(10)
        operation = client.operations.get(operation)

    generated_video = operation.result.generated_videos[0]
    # Save the MP4 file
    client.files.download(file=generated_video.video, path=output_filename)
    print(f"Saved: {output_filename}")
    return output_filename

def stitch_clips(clip1_path, clip2_path, final_output="final_stitched_video.mp4"):
    """Merges the two 8-second clips into one continuous 16-second video."""
    print("Stitching clips together...")
    clip1 = VideoFileClip(clip1_path)
    clip2 = VideoFileClip(clip2_path)
    
    final_clip = concatenate_videoclips([clip1, clip2], method="compose")
    final_clip.write_videofile(final_output, fps=24, codec="libx264")
    
    clip1.close()
    clip2.close()
    return final_output

def run_full_pipeline(user_script):
    print("=== STEP 1: Analyzing Script with Gemini ===")
    ai_output = generate_video_prompts_and_seo(user_script)
    
    # Parse Gemini output
    lines = ai_output.strip().split("\n")
    p1 = [l.replace("PROMPT 1:", "").strip() for l in lines if l.startswith("PROMPT 1:")][0]
    p2 = [l.replace("PROMPT 2:", "").strip() for l in lines if l.startswith("PROMPT 2:")][0]
    title = [l.replace("TITLE:", "").strip() for l in lines if l.startswith("TITLE:")][0]
    desc = [l.replace("DESCRIPTION:", "").strip() for l in lines if l.startswith("DESCRIPTION:")][0]

    print(f"\nTitle: {title}")
    print(f"Prompt 1: {p1}")
    print(f"Prompt 2: {p2}")

    print("\n=== STEP 2: Generating Clip 1 (8s) with Veo ===")
    clip1 = generate_veo_clip(p1, "clip1.mp4")

    print("\n=== STEP 3: Generating Clip 2 (8s) with Veo ===")
    clip2 = generate_veo_clip(p2, "clip2.mp4")

    print("\n=== STEP 4: Merging Clips into Final Video ===")
    final_video = stitch_clips(clip1, clip2, "final_video.mp4")

    print("\n=== STEP 5: Uploading to YouTube ===")
    upload_video(
        file_path=final_video,
        title=title,
        description=desc,
        tags=["shorts", "ai", "veo"],
        privacy="unlisted"  # Uploads as unlisted so you can check it first!
    )
    print("\n🎉 Complete! The video has been generated and uploaded to your channel.")

if __name__ == "__main__":
    # Test script - replace with any idea or script you want
    my_script = "Did you know that neutron stars spin at 600 rotations per second? If you stood on one, gravity would crush you instantly into pure atomic soup."
    run_full_pipeline(my_script)