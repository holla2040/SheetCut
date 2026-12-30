"""A photograph -> flat black and white art that can be cut from one sheet, redrawn by Google's Gemini.

The method and the first prompt are NeedItMakeIt's (https://youtu.be/OXh7r_nBAEA), taken from github.com/holla2040/notan-cut.
Each redraw sends the picture to Google and is a paid call on the key in GEMINI_API_KEY. Nothing is sent without that key.
"""
import json
import os
import re
import urllib.error
import urllib.request

from drawio import g

MODEL = "gemini-3-pro-image"
URL = f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent"

DRAW = (
    "Convert this image into Notan style to be suitable to cut using a fiber laser from a sheet of metal, avoid lines which are too thin for the laser to cut. "
    "Add as much detail as possible while considering the structure of the finished metal wall art. "
    "Use the highlights in the image as a reference for where to have the added detail; the face, eyes and hair or fur all need to have as much detail as possible to resemble the original image well. "
    "The face can have the most detail. Ignore the background in the image. "
    "The resulting image needs to be 2 dimensional without shadows, solid black on a plain white background. Use only pure black and pure white, no grey. "
    "Make sure all areas have enough connection between dark areas so there are no tiny sections wanting to fall away from the rest. "
    "Remove extremely small sections of black and either combine them with other sections, or replace them with white. "
    "On a face, connect the features by extending lines that are already there along the real anatomy: the smile folds, the side of the nose and the eyebrows into the hair. "
    "No line may continue outward from the corners of the mouth into the cheeks.")


def redraw(q):
    """{"picture": "data:image/...;base64,..."} -> {"picture"}, or {"missing": True} without a key."""
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not key:
        return dict(missing=True)
    m = re.fullmatch(r"data:(image/(?:png|jpeg));base64,([A-Za-z0-9+/=]+)", q["picture"])
    if not m:
        raise g.JobError("the picture couldn't be read")
    body = dict(contents=[dict(parts=[dict(inline_data=dict(mime_type=m[1], data=m[2])), dict(text=DRAW)])],
                generationConfig=dict(responseModalities=["TEXT", "IMAGE"], imageConfig=dict(imageSize="2K")))
    try:
        with urllib.request.urlopen(urllib.request.Request(URL, json.dumps(body).encode(), {"Content-Type": "application/json", "x-goog-api-key": key}), timeout=300) as r:
            got = json.load(r)
    except urllib.error.HTTPError as e:
        try:
            why = json.load(e)["error"]["message"]
        except (ValueError, KeyError, TypeError):
            why = e.reason
        raise g.JobError(f"Gemini said no: {str(why)[:300]}") from None
    except OSError as e:
        raise g.JobError(f"Gemini couldn't be reached: {getattr(e, 'reason', e)}") from None
    first = (got.get("candidates") or [{}])[0]
    parts = (first.get("content") or {}).get("parts") or []
    art = [p["inlineData"] for p in parts if "inlineData" in p]
    if not art:
        why = " ".join(p.get("text", "") for p in parts) or (got.get("promptFeedback") or {}).get("blockReason") or first.get("finishReason") or "no reason given"
        raise g.JobError(f"Gemini sent no picture back: {why[:300]}")
    return dict(picture=f"data:{art[-1].get('mimeType', 'image/png')};base64,{art[-1]['data']}")
