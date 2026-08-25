import os
import asyncio
import logging
from dotenv import load_dotenv
from telegram import Update
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes, ConversationHandler
import edge_tts
from moviepy import VideoFileClip, AudioFileClip, concatenate_videoclips
from google import genai

# Setup logging
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)

# Load environment variables
load_dotenv()
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY")
TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN")

if not GEMINI_API_KEY:
    logging.error("GEMINI_API_KEY is not set.")
if not TELEGRAM_BOT_TOKEN:
    logging.error("TELEGRAM_BOT_TOKEN is not set.")

# Initialize Gemini Client
client = genai.Client(api_key=GEMINI_API_KEY)

# States for ConversationHandler
WAIT_FOR_SCRIPT = 1
WAIT_FOR_VIDEO_1 = 2
WAIT_FOR_VIDEO_2 = 3

# --- Helper Functions from Local Producer ---

async def generate_voiceover(script_text, output_path="temp_voiceover.mp3", voice="en-US-ChristopherNeural"):
    """Generates voiceover using edge-tts."""
    communicate = edge_tts.Communicate(script_text, voice)
    await communicate.save(output_path)
    return output_path

def stitch_and_sync_video(clip1_path, clip2_path, audio_path, output_path="final_bot_short.mp4"):
    """Stitches videos, loops to match audio, and exports final video."""
    audio_clip = AudioFileClip(audio_path)
    audio_duration = audio_clip.duration
    
    video_clips = [VideoFileClip(clip1_path), VideoFileClip(clip2_path)]
    base_video = concatenate_videoclips(video_clips, method="compose")
    base_duration = base_video.duration
    
    repeats = int(audio_duration / base_duration) + 1
    looped_clips = [base_video] * repeats
    extended_video = concatenate_videoclips(looped_clips, method="compose")
    
    final_video = extended_video.subclipped(0, audio_duration)
    final_video = final_video.with_audio(audio_clip)
    
    final_video.write_videofile(
        output_path, 
        fps=24, 
        codec="libx264", 
        audio_codec="aac",
        logger=None
    )
    
    audio_clip.close()
    for vc in video_clips:
        vc.close()
    base_video.close()
    final_video.close()
    
    return output_path

# --- Telegram Bot Handlers ---

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Starts the conversation and asks for the script."""
    await update.message.reply_text(
        "👋 Welcome to the AI Video Producer Bot!\n\n"
        "Please send me the **Script or Story** you want to turn into a video."
    )
    return WAIT_FOR_SCRIPT

async def handle_script(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Processes the script, generates Veo prompts via Gemini, and asks for Video 1."""
    script_text = update.message.text
    # Store script in context for later audio generation
    context.user_data['script'] = script_text
    
    await update.message.reply_text("⏳ Analyzing script and generating Veo prompts...")
    
    prompt = f"""
    You are a YouTube Shorts director. Given this script:
    "{script_text}"

    Create two detailed 8-second visual scene prompts for a video generation model (like Google Veo).
    Output EXACTLY in this format (no extra text):
    PROMPT 1: <Detailed visual prompt for the first 8-second clip>
    PROMPT 2: <Detailed visual prompt for the second 8-second clip>
    """
    
    try:
        response = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=prompt
        )
        
        output = response.text.strip()
        lines = output.split('\n')
        p1 = [l.replace("PROMPT 1:", "").strip() for l in lines if l.startswith("PROMPT 1:")][0]
        p2 = [l.replace("PROMPT 2:", "").strip() for l in lines if l.startswith("PROMPT 2:")][0]
        
        await update.message.reply_text(
            f"🎬 **Here are your Veo Prompts!**\n\n"
            f"**PROMPT 1:**\n{p1}\n\n"
            f"**PROMPT 2:**\n{p2}\n\n"
            f"Please generate these in Google Veo, then **upload Video 1 here**."
        )
        return WAIT_FOR_VIDEO_1
    except Exception as e:
        await update.message.reply_text(f"❌ Error generating prompts: {e}\nPlease try sending your script again.")
        return WAIT_FOR_SCRIPT

async def handle_video_1(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Receives Video 1 and asks for Video 2."""
    if not update.message.video and not update.message.document:
         await update.message.reply_text("Please upload a valid video file for Clip 1.")
         return WAIT_FOR_VIDEO_1

    await update.message.reply_text("⏳ Downloading Video 1...")
    
    file = await (update.message.video or update.message.document).get_file()
    clip1_path = f"bot_clip1_{update.message.chat_id}.mp4"
    await file.download_to_drive(clip1_path)
    context.user_data['clip1_path'] = clip1_path
    
    await update.message.reply_text("✅ Video 1 received! Now **upload Video 2**.")
    return WAIT_FOR_VIDEO_2

async def handle_video_2(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Receives Video 2, generates audio, stitches video, and sends the final output."""
    if not update.message.video and not update.message.document:
         await update.message.reply_text("Please upload a valid video file for Clip 2.")
         return WAIT_FOR_VIDEO_2

    await update.message.reply_text("⏳ Downloading Video 2...")
    
    file = await (update.message.video or update.message.document).get_file()
    clip2_path = f"bot_clip2_{update.message.chat_id}.mp4"
    await file.download_to_drive(clip2_path)
    
    script_text = context.user_data['script']
    clip1_path = context.user_data['clip1_path']
    
    audio_path = f"bot_audio_{update.message.chat_id}.mp3"
    final_output = f"bot_final_{update.message.chat_id}.mp4"
    
    try:
        await update.message.reply_text("🎙️ Generating neural voiceover...")
        await generate_voiceover(script_text, output_path=audio_path)
        
        await update.message.reply_text("🎞️ Stitching and syncing videos. This may take a minute...")
        stitch_and_sync_video(clip1_path, clip2_path, audio_path, output_path=final_output)
        
        await update.message.reply_text("✅ Video rendered successfully! Uploading it to you now...")
        
        with open(final_output, 'rb') as video_file:
            await update.message.reply_video(video=video_file, caption="Here is your final synced video! 🎉\nSend another script to start again.")
            
    except Exception as e:
        await update.message.reply_text(f"❌ Error during processing: {e}")
    finally:
        # Cleanup temporary files
        for p in [clip1_path, clip2_path, audio_path, final_output]:
            if os.path.exists(p):
                os.remove(p)
                
    return WAIT_FOR_SCRIPT

async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Cancels and ends the conversation."""
    await update.message.reply_text("Workflow cancelled. Send /start to begin again.")
    return ConversationHandler.END

def main():
    if not TELEGRAM_BOT_TOKEN:
        print("Error: TELEGRAM_BOT_TOKEN is not set.")
        return

    application = Application.builder().token(TELEGRAM_BOT_TOKEN).build()

    conv_handler = ConversationHandler(
        entry_points=[CommandHandler('start', start)],
        states={
            WAIT_FOR_SCRIPT: [MessageHandler(filters.TEXT & ~filters.COMMAND, handle_script)],
            WAIT_FOR_VIDEO_1: [MessageHandler(filters.VIDEO | filters.Document.VIDEO, handle_video_1)],
            WAIT_FOR_VIDEO_2: [MessageHandler(filters.VIDEO | filters.Document.VIDEO, handle_video_2)],
        },
        fallbacks=[CommandHandler('cancel', cancel)],
    )

    application.add_handler(conv_handler)
    
    print("Telegram Bot is running! Press Ctrl+C to stop.")
    application.run_polling()

if __name__ == '__main__':
    main()
