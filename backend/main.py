from typing import Literal
from fastapi import FastAPI
import httpx
app = FastAPI()


@app.get("/api/health")
def health():
    return {"message": "Backend connected"}

from fastapi import Query

RESTAURANTS = [
    {"id": 1, "name": "Juniper Room", "walk_minutes": 23, "vegetarian": True, "quiet_score": 10},
    {"id": 2, "name": "Olive & Oak", "walk_minutes": 12, "vegetarian": True, "quiet_score": 9},
    {"id": 3, "name": "Mercer Kitchen", "walk_minutes": 8, "vegetarian": False, "quiet_score": 8},
    {"id": 4, "name": "Fern Table", "walk_minutes": 15, "vegetarian": True, "quiet_score": 7},
]


@app.get("/api/restaurants")
def search_restaurants(
    max_walk_minutes: int = Query(default=15, ge=1, le=60),
    vegetarian_only: bool = False,
):
    matches = [
        restaurant
        for restaurant in RESTAURANTS
        if restaurant["walk_minutes"] <= max_walk_minutes
        and (not vegetarian_only or restaurant["vegetarian"])
    ]
    return sorted(matches, key=lambda restaurant: restaurant["quiet_score"], reverse=True) 

@app.get("/api/compare")
def compare_search(
    max_walk_minutes: int = Query(default=15, ge=1, le=60),
    vegetarian_only: bool = False,
):
    ranked = sorted(
        RESTAURANTS,
        key=lambda restaurant: restaurant["quiet_score"],
        reverse=True,
    )

    baseline = []
    for restaurant in ranked[:3]:
        violations = []
        walk = restaurant["walk_minutes"]

        if walk > max_walk_minutes:
            violations.append(f"{walk} min walk exceeds the {max_walk_minutes} min limit")

        if vegetarian_only and not restaurant["vegetarian"]:
            violations.append("No vegetarian main")

        baseline.append({**restaurant, "violations": violations})

    filtered = search_restaurants(max_walk_minutes, vegetarian_only)[:3]

    return {"baseline": baseline, "filtered": filtered}

import os

from fastapi import HTTPException
from openai import OpenAI, OpenAIError
from pydantic import BaseModel, Field, ValidationError


class DiningRequest(BaseModel):
    message: str = Field(min_length=1, max_length=500)


class SearchArguments(BaseModel):
    max_walk_minutes: int = Field(strict=True, ge=1, le=60)
    vegetarian_only: bool = Field(strict=True)


@app.post("/api/agent/compare")
def agent_compare(request: DiningRequest):
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise HTTPException(status_code=503, detail="GEMINI_API_KEY is missing.")

    client = OpenAI(
        api_key=api_key,
        base_url="https://generativelanguage.googleapis.com/v1beta/openai/",
        timeout=20.0,
        max_retries=0,
    )

    try:
        response = client.chat.completions.create(
            model="gemini-3.5-flash-lite",
            messages=[
                {
                    "role": "system",
                    "content": (
                        "Call compare_restaurants with the diner's search criteria. "
                        "Use 15 minutes when no walking limit is given. "
                        "Set vegetarian_only to true when a vegetarian main is required."
                    ),
                },
                {"role": "user", "content": request.message},
            ],
            tools=[
                {
                    "type": "function",
                    "function": {
                        "name": "compare_restaurants",
                        "description": "Compare two restaurant search strategies.",
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "max_walk_minutes": {"type": "integer"},
                                "vegetarian_only": {"type": "boolean"},
                            },
                            "required": ["max_walk_minutes", "vegetarian_only"],
                        },
                    },
                }
            ],
            tool_choice="required",
        )
    except OpenAIError as error:
        print(
            f"Gemini request failed: {type(error).__name__}, "
            f"status={getattr(error, 'status_code', None)}, "
            f"code={getattr(error, 'code', None)}"
        )
        raise HTTPException(
            status_code=502,
            detail="Gemini request failed. Check the backend terminal.",
        ) from error

    tool_calls = response.choices[0].message.tool_calls if response.choices else []
    for call in tool_calls or []:
        if call.type != "function" or call.function.name != "compare_restaurants":
            continue

        try:
            arguments = SearchArguments.model_validate_json(call.function.arguments)
        except ValidationError as error:
            raise HTTPException(
                status_code=422,
                detail="Search requires a walking limit from 1 to 60 minutes.",
            ) from error

        comparison = compare_search(
            arguments.max_walk_minutes,
            arguments.vegetarian_only,
        )
        return {
            "trace": {
                "model": response.model,
                "tool": call.function.name,
                "arguments": arguments.model_dump(),
                "filtered_count": len(comparison["filtered"]),
            },
            **comparison,
        }

    raise HTTPException(status_code=502, detail="Gemini returned no search tool call.")

@app.get("/api/nearby-restaurants")
def nearby_restaurants(
    max_walk_minutes: int = Query(default=15, ge=1, le=60),
):
    api_key = os.getenv("GOOGLE_MAPS_API_KEY")
    if not api_key:
        raise HTTPException(status_code=503, detail="GOOGLE_MAPS_API_KEY is missing.")

    ohio_union = {"latitude": 39.99784, "longitude": -83.00852}

    try:
        response = httpx.post(
            "https://places.googleapis.com/v1/places:searchNearby",
            headers={
                "X-Goog-Api-Key": api_key,
                "X-Goog-FieldMask": (
                    "places.displayName,places.formattedAddress,routingSummaries"
                ),
            },
            json={
                "includedTypes": ["restaurant"],
                "maxResultCount": 10,
                "rankPreference": "DISTANCE",
                "locationRestriction": {
                    "circle": {"center": ohio_union, "radius": 2000.0}
                },
                "routingParameters": {
                    "origin": ohio_union,
                    "travelMode": "WALK",
                },
            },
            timeout=10.0,
        )
        response.raise_for_status()
    except httpx.HTTPStatusError as error:
        raise HTTPException(
            status_code=502,
            detail=f"Google Places returned HTTP {error.response.status_code}.",
        ) from error
    except httpx.RequestError as error:
        raise HTTPException(
            status_code=502,
            detail="Could not reach Google Places.",
        ) from error

    data = response.json()
    places = data.get("places", [])
    summaries = data.get("routingSummaries", [])
    restaurants = []
    unknown_route_count = 0

    for index, place in enumerate(places):
        summary = summaries[index] if index < len(summaries) else {}
        legs = summary.get("legs", [])
        if not legs or any("duration" not in leg for leg in legs):
            unknown_route_count += 1
            continue

        walk_seconds = sum(float(leg["duration"].removesuffix("s")) for leg in legs)
        if walk_seconds > max_walk_minutes * 60:
            continue

        restaurants.append({
            "name": place.get("displayName", {}).get("text"),
            "address": place.get("formattedAddress"),
            "walk_seconds": walk_seconds,
            "walk_minutes": round(walk_seconds / 60, 1),
        })

    restaurants.sort(key=lambda restaurant: restaurant["walk_seconds"])

    return {
        "origin": "Ohio Union",
        "max_walk_minutes": max_walk_minutes,
        "candidate_count": len(places),
        "unknown_route_count": unknown_route_count,
        "restaurants": restaurants,
    }
class NearbyDiningRequest(DiningRequest):
    previous_max_walk_minutes: int | None = Field(
        default=None, strict=True, ge=1, le=60
    )


class NearbySearchArguments(BaseModel):
    intent: Literal["search", "clarify", "unsupported"]
    max_walk_minutes: int | None = Field(
        default=None, strict=True, ge=1, le=60
    )





@app.post("/api/agent/nearby-restaurants")
def agent_nearby_restaurants(request: NearbyDiningRequest):
    gemini_key = os.getenv("GEMINI_API_KEY")
    if not gemini_key:
        raise HTTPException(status_code=503, detail="GEMINI_API_KEY is missing.")
    if not os.getenv("GOOGLE_MAPS_API_KEY"):
        raise HTTPException(status_code=503, detail="GOOGLE_MAPS_API_KEY is missing.")

    client = OpenAI(
        api_key=gemini_key,
        base_url="https://generativelanguage.googleapis.com/v1beta/openai/",
        timeout=20.0,
        max_retries=0,
    )

    try:
        response = client.chat.completions.create(
            model="gemini-3.5-flash-lite",
                        messages=[
                {
                    "role": "system",
                                        "content": (
                        "Classify the request for a restaurant search near Ohio Union. "
                        "Use intent='search' for a restaurant search or a clear "
                        "update to the walking limit. For example, 'actually, make "
                        "it five' updates an existing walking limit to five minutes. "
                        "For a clear search without a walking limit, reuse the "
                        "previous limit if one exists, otherwise use 15 minutes. "
                        "Use intent='clarify' if the request is too vague to act on. "
                        "Use intent='unsupported' for booking, payments, or searches "
                        "centered somewhere other than Ohio Union. "
                        "Only include max_walk_minutes for intent='search'. "
                        f"Previous walking limit in minutes: "
                        f"{request.previous_max_walk_minutes}."
                    ),
                },
                {"role": "user", "content": request.message},
            ],
            tools=[
                {
                    "type": "function",
                    "function": {
                        "name": "search_near_ohio_union",
                        "description": "Search restaurants within a walking limit of Ohio Union.",
                                                "parameters": {
                            "type": "object",
                            "properties": {
                                "intent": {
                                    "type": "string",
                                    "enum": ["search", "clarify", "unsupported"],
                                },
                                "max_walk_minutes": {"type": "integer"},
                            },
                            "required": ["intent"],
                        },
                    },
                }
            ],
            tool_choice="required",
        )
    except OpenAIError as error:
        print(
            f"Gemini nearby search failed: {type(error).__name__}, "
            f"status={getattr(error, 'status_code', None)}, "
            f"code={getattr(error, 'code', None)}"
        )
        raise HTTPException(status_code=502, detail="Gemini request failed.") from error

    tool_calls = response.choices[0].message.tool_calls if response.choices else []
    for call in tool_calls or []:
        if call.type != "function" or call.function.name != "search_near_ohio_union":
            continue

        try:
            arguments = NearbySearchArguments.model_validate_json(
                call.function.arguments
            )
        except ValidationError as error:
            raise HTTPException(
                status_code=422,
                detail="Invalid search parameters. Try a walking limit from 1 to 60 minutes.",
            ) from error

        if arguments.intent == "unsupported":
            raise HTTPException(
                status_code=400,
                detail=(
                    "TableTrace can find restaurants and walking routes near "
                    "Ohio Union. Restaurant reservations are unavailable."
                ),
            )

        if arguments.intent == "clarify" or arguments.max_walk_minutes is None:
            raise HTTPException(
                status_code=422,
                detail="What walking limit should I use from Ohio Union?",
            )

        result = nearby_restaurants(arguments.max_walk_minutes)
        return {
            **result,
            "trace": {
                "model": response.model,
                "tool": call.function.name,
                "arguments": arguments.model_dump(),
                "previous_max_walk_minutes": request.previous_max_walk_minutes,
                "candidate_count": result["candidate_count"],
                "matched_count": len(result["restaurants"]),
            },
        }

    raise HTTPException(
        status_code=502,
        detail="Gemini returned no nearby search tool call.",
    )