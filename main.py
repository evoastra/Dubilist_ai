import base64
from typing import List, Optional
import httpx
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from google import genai
from dotenv import load_dotenv
from pydantic import BaseModel
from urllib.parse import unquote

# --------------------------------------------------
# Load environment variables
# --------------------------------------------------
load_dotenv()



GEMINI_API_KEY = "AIzaSyAYi8_ZS419pCGpgUbnEws-9UXHas1wfxI"  # Replace with your actual key or use os.getenv("GEMINI_API_KEY")
if not GEMINI_API_KEY:
    raise ValueError("GEMINI_API_KEY not found in environment variables!")

# --------------------------------------------------
# Initialize Gemini client
# --------------------------------------------------
client = genai.Client(api_key=GEMINI_API_KEY)

MODEL_NAME = "gemini-2.5-flash"

# --------------------------------------------------
# FastAPI App
# --------------------------------------------------
app = FastAPI(
    title="Listing Description Generator API",
    description="Generates professional 90–110 word listing descriptions using Gemini AI with optional image analysis.",
    version="1.2.0"
)

# --------------------------------------------------
# Enable CORS (required for frontend usage)
# --------------------------------------------------
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Restrict in production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# --------------------------------------------------
# Prompt Template
# --------------------------------------------------
PROMPT_TEMPLATE = """
You are a professional copywriter for a classified listings platform.

TASK:
Write a clear, friendly, and accurate product or listing description of EXACTLY 90–110 words
using SIMPLE ENGLISH that is easy for anyone to understand.

LANGUAGE RULES:
- Use short sentences.
- Use common, everyday words.
- Avoid technical, legal, or sales-heavy language.

CONTENT RULES (STRICT):
1. If an image is provided and usable:
   - Describe only what is clearly visible.
2. If no image is provided or the image cannot be analyzed:
   - Do NOT guess visual details.
   - Use ONLY the user-provided listing details.
3. NEVER invent features or damage.
4. Keep the tone honest and professional.
5. End with a simple call to action.
6. No emojis, bullets, headings, or markdown.

STRUCTURE (MANDATORY):
- Introduction
- Main details
- Value and suitability
- Call to action

User-provided listing details:
{user_details}
"""

# --------------------------------------------------
# Request Model
# --------------------------------------------------
class GenerateRequest(BaseModel):
    user_id: str
    user_details: dict
    images: Optional[List[str]] = None

# --------------------------------------------------
# Helper Function
# --------------------------------------------------
def format_user_details(details: dict) -> str:
    return "\n".join([f"{k}: {v}" for k, v in details.items()])

# --------------------------------------------------
# Health Check
# --------------------------------------------------
@app.get("/")
async def root():
    return {"message": "Listing Description Generator API is running!"}

# --------------------------------------------------
# Main Endpoint
# --------------------------------------------------
@app.post("/generate-description")
async def generate_description(request: Request):
    try:
        body = await request.json()
        req = GenerateRequest(**body)
    except Exception as e:
        return JSONResponse(status_code=400, content={"error": str(e)})

    formatted_details = format_user_details(req.user_details)
    prompt = PROMPT_TEMPLATE.format(user_details=formatted_details)

    contents = [prompt]

    # --------------------------------------------------
    # Fetch images asynchronously
    # --------------------------------------------------
    if req.images:
        async with httpx.AsyncClient(timeout=30) as http_client:
            for image_url in req.images:
                image_url = unquote(image_url.strip())
                try:
                    response = await http_client.get(image_url)
                    response.raise_for_status()

                    image_base64 = base64.b64encode(response.content).decode("utf-8")
                    mime_type = response.headers.get("Content-Type", "image/jpeg")

                    contents.append({
                        "inline_data": {
                            "mime_type": mime_type,
                            "data": image_base64
                        }
                    })
                except Exception as e:
                    print(f"Image skipped: {e}")
                    continue

    # --------------------------------------------------
    # Generate description using Gemini
    # --------------------------------------------------
    try:
        response = client.models.generate_content(
            model=MODEL_NAME,
            contents=contents
        )

        description = response.text.strip()
        word_count = len(description.split())

    except Exception as e:
        return JSONResponse(
            status_code=500,
            content={
                "user_id": req.user_id,
                "error": "Gemini generation failed",
                "detail": str(e)
            }
        )

    return JSONResponse(
        content={
            "user_id": req.user_id,
            "description": description,
            "word_count": word_count
        }
    )
