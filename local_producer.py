import os
import sys
import asyncio
import argparse
import edge_tts
from moviepy import VideoFileClip, AudioFileClip, concatenate_videoclips

# Import the YouTube uploader function from your existing upload.py
from upload import upload_video

async def generate_voiceover(script_text, output_path="voiceover.mp3", voice="en-US-ChristopherNeural"):
    """
    Uses edge-tts to generate a high-quality neural voiceover asynchronously.
    """
    print(f"Generating voiceover using voice: {voice}...")
    communicate = edge_tts.Communicate(script_text, voice)
    await communicate.save(output_path)
    print(f"Saved voiceover to {output_path}")
    return output_path

def stitch_and_sync_video(clip_paths, audio_path, output_path="final_short.mp4"):
    """
    Concatenates input clips, matches duration to the audio track by looping,
    attaches the audio, and exports the final 9:16 video.
    """
    print("\nLoading audio and video clips...")
    audio_clip = AudioFileClip(audio_path)
    audio_duration = audio_clip.duration
    
    video_clips = []
    for path in clip_paths:
        if not os.path.exists(path):
            raise FileNotFoundError(f"Video clip not found: {path}")
        video_clips.append(VideoFileClip(path))
        
    if not video_clips:
        raise ValueError("No video clips provided.")

    print("Concatenating video clips...")
    base_video = concatenate_videoclips(video_clips, method="compose")
    base_duration = base_video.duration
    
    # Calculate how many times we need to loop the base video to cover the audio duration
    repeats = int(audio_duration / base_duration) + 1
    
    print(f"Audio duration: {audio_duration:.2f}s, Base video duration: {base_duration:.2f}s")
    print(f"Looping video {repeats} times to match audio...")
    
    looped_clips = [base_video] * repeats
    extended_video = concatenate_videoclips(looped_clips, method="compose")
    
    print("Trimming excess video and attaching audio...")
    final_video = extended_video.subclipped(0, audio_duration)
    final_video = final_video.with_audio(audio_clip)
    
    print(f"Exporting final video to {output_path}...")
    # Render settings optimized for shorts/reels
    final_video.write_videofile(
        output_path, 
        fps=24, 
        codec="libx264", 
        audio_codec="aac",
        logger=None # Suppress verbose moviepy progress bar to keep logs clean
    )
    
    # Close clips to free resources
    audio_clip.close()
    for vc in video_clips:
        vc.close()
    base_video.close()
    final_video.close()
    
    print(f"Successfully exported {output_path}!")
    return output_path

def upload_to_youtube_wrapper(video_path, title, description):
    """
    Reuses the authenticated OAuth flow from upload.py.
    """
    print(f"\n=== Uploading to YouTube ===")
    try:
        upload_video(
            file_path=video_path,
            title=title,
            description=description,
            tags=["shorts", "ai", "voiceover", "automation"],
            privacy="unlisted"
        )
        print("\nComplete! The video has been uploaded.")
    except Exception as e:
        print(f"\nError uploading to YouTube: {e}")

async def main_async(args):
    # Step 1: Voiceover
    audio_file = await generate_voiceover(args.script, output_path="voiceover.mp3", voice=args.voice)
    
    # Step 2: Stitch & Sync
    final_video = stitch_and_sync_video(args.clips, audio_file, output_path="final_short.mp4")
    
    # Step 3: Upload
    upload_to_youtube_wrapper(
        video_path=final_video, 
        title=args.title, 
        description="Auto-generated using local producer pipeline."
    )

def main():
    parser = argparse.ArgumentParser(description="Zero-cost Local Video Production Pipeline")
    parser.add_argument(
        "--script", 
        type=str, 
        required=True,
        help="The script text for the voiceover."
    )
    parser.add_argument(
        "--title", 
        type=str, 
        required=True,
        help="The YouTube title for the video."
    )
    parser.add_argument(
        "--clips", 
        nargs="+", 
        required=True,
        help="List of paths to the video clips to merge (e.g. clip1.mp4 clip2.mp4)"
    )
    parser.add_argument(
        "--voice", 
        type=str, 
        default="en-US-ChristopherNeural",
        help="The edge-tts voice to use (default: en-US-ChristopherNeural)"
    )
    
    args = parser.parse_args()
    
    # Input validation
    for clip in args.clips:
        if not os.path.exists(clip):
            print(f"Error: Input video clip '{clip}' does not exist.")
            sys.exit(1)
            
    try:
        asyncio.run(main_async(args))
    except Exception as e:
        print(f"\nPipeline failed: {e}")

if __name__ == "__main__":
    main()
