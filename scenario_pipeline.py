import os
import time
import argparse
from dotenv import load_dotenv
from moviepy import VideoFileClip, concatenate_videoclips
from google import genai
from google.genai import types

# Import the YouTube uploader function from the existing upload.py
from upload import upload_video

# Load environment variables
load_dotenv()

GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY")
if not GEMINI_API_KEY:
    raise ValueError("Please set GEMINI_API_KEY in your .env file or environment variables.")

client = genai.Client(api_key=GEMINI_API_KEY)

def expand_scenario(scenario_text):
    """
    Calls gemini-2.5-flash to turn a raw scenario into TWO continuous 8-second 
    visual scene prompts (specifying camera angles, 9:16 vertical framing, lighting) 
    + an SEO YouTube Title & Description.
    """
    print("=== STEP 1: Expanding Scenario with Gemini ===")
    prompt = f"""
    You are a YouTube Shorts director. Given this simple scenario:
    "{scenario_text}"

    Create two detailed 8-second visual scene prompts for a video generation model.
    Specify camera angles, 9:16 vertical framing, lighting, and movement.
    Also, generate a catchy YouTube Shorts title (under 60 chars with #shorts) and an SEO description.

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
    
    output = response.text.strip()
    
    lines = output.split('\n')
    p1 = [l.replace("PROMPT 1:", "").strip() for l in lines if l.startswith("PROMPT 1:")][0]
    p2 = [l.replace("PROMPT 2:", "").strip() for l in lines if l.startswith("PROMPT 2:")][0]
    title = [l.replace("TITLE:", "").strip() for l in lines if l.startswith("TITLE:")][0]
    desc = [l.replace("DESCRIPTION:", "").strip() for l in lines if l.startswith("DESCRIPTION:")][0]
    
    print(f"Title: {title}")
    print(f"Prompt 1: {p1}")
    print(f"Prompt 2: {p2}")
    
    return p1, p2, title, desc

def generate_veo_clips(scene1_prompt, scene2_prompt):
    """
    Submits each scene to the veo-2.0-generate-001 model (duration: 8s, aspect_ratio: 9:16), 
    polls operations until complete, and downloads scene_1.mp4 and scene_2.mp4.
    """
    def generate_single_clip(prompt_text, output_filename):
        print(f"Submitting to Veo: {prompt_text[:50]}...")
        operation = client.models.generate_videos(
            model="veo-3.1-generate-preview",
            source=types.GenerateVideosSource(prompt=prompt_text),
            config=types.GenerateVideosConfig(
                aspect_ratio="9:16",
                duration_seconds=8
            )
        )
        
        while not operation.done:
            print(f"Rendering {output_filename} on Google Cloud... (checking in 10s)")
            time.sleep(10)
            operation = client.operations.get(operation)
        
        generated_video = operation.result.generated_videos[0]
        client.files.download(file=generated_video.video, path=output_filename)
        print(f"Saved: {output_filename}")
        return output_filename

    print("\n=== STEP 2: Generating Clip 1 (8s) with Veo ===")
    clip1_path = generate_single_clip(scene1_prompt, "scene_1.mp4")
    
    print("\n=== STEP 3: Generating Clip 2 (8s) with Veo ===")
    clip2_path = generate_single_clip(scene2_prompt, "scene_2.mp4")
    
    return clip1_path, clip2_path

def stitch_videos(clip1_path, clip2_path, output_path="final_short.mp4"):
    """
    Uses MoviePy to concatenate the two 8s clips into a seamless 16s final_short.mp4.
    """
    print(f"\n=== STEP 4: Merging Clips into {output_path} ===")
    clip1 = VideoFileClip(clip1_path)
    clip2 = VideoFileClip(clip2_path)
    
    final_clip = concatenate_videoclips([clip1, clip2], method="compose")
    final_clip.write_videofile(output_path, fps=24, codec="libx264")
    
    clip1.close()
    clip2.close()
    
    print(f"Stitched video saved to {output_path}")
    return output_path

def upload_to_youtube_wrapper(video_path, title, description):
    """
    Reuses the authenticated OAuth flow from upload.py.
    """
    print(f"\n=== STEP 5: Uploading to YouTube ===")
    try:
        upload_video(
            file_path=video_path,
            title=title,
            description=description,
            tags=["shorts", "ai", "veo", "python", "automation"],
            privacy="unlisted"
        )
        print("\nComplete! The video has been generated and uploaded.")
    except Exception as e:
        print(f"\nError uploading to YouTube: {e}")

def main():
    parser = argparse.ArgumentParser(description="End-to-end Video Pipeline with Gemini and Veo")
    parser.add_argument(
        "--scenario", 
        type=str, 
        default="A cyberpunk city at night with flying cars, transitioning into a close up of a neon sign.",
        help="A 1-line scenario prompt to generate the video."
    )
    
    args = parser.parse_args()
    
    try:
        # Step 1: Expand scenario
        p1, p2, title, desc = expand_scenario(args.scenario)
        
        # Step 2 & 3: Generate Veo Clips
        clip1, clip2 = generate_veo_clips(p1, p2)
        
        # Step 4: Stitch Videos
        final_video = stitch_videos(clip1, clip2, "final_short.mp4")
        
        # Step 5: Upload to YouTube
        upload_to_youtube_wrapper(final_video, title, desc)
        
    except Exception as e:
        print(f"\nPipeline failed: {e}")

if __name__ == "__main__":
    main()
