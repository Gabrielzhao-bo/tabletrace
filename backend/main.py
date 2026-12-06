import sqlite3
from contextlib import closing
from pathlib import Path
from fastapi.staticfiles import StaticFiles
from typing import Annotated, Literal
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
    cuisine: Literal["any", "korean", "japanese", "chinese", "mexican", "italian"] = "any",
    min_rating: Annotated[float | None, Query(ge=1, le=5)] = None,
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
                    "places.displayName,places.formattedAddress,"
"places.rating,places.userRatingCount,routingSummaries"
                ),
            },
            json={
                "includedTypes": ["restaurant" if cuisine == "any" else f"{cuisine}_restaurant"],
"maxResultCount": 20,
                "rankPreference": "DISTANCE",
                "locationRestriction": {
                    "circle": {"center": ohio_union, "radius": 5000.0}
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

        rating = place.get("rating")
        if min_rating is not None and (rating is None or rating < min_rating):
         continue

        restaurants.append({
            "name": place.get("displayName", {}).get("text"),
            "address": place.get("formattedAddress"),
            "walk_seconds": walk_seconds,
            "walk_minutes": round(walk_seconds / 60, 1),
                     "rating": rating,
         "rating_count": place.get("userRatingCount"),
        })

    restaurants.sort(key=lambda restaurant: restaurant["walk_seconds"])

    return {
        "origin": "Ohio Union",
        "max_walk_minutes": max_walk_minutes,
        "candidate_count": len(places),
        "unknown_route_count": unknown_route_count,
             "restaurants": restaurants[:20],
    }
class NearbyChatFilters(BaseModel):
    max_walk_minutes: int = Field(strict=True, ge=1, le=60)
    cuisine: Literal["any", "korean", "japanese", "chinese", "mexican", "italian"] = "any"
    min_rating: float | None = Field(default=None, ge=1, le=5)


class NearbyDiningRequest(DiningRequest):
    previous_max_walk_minutes: int | None = Field(
        default=None, strict=True, ge=1, le=60
    )
    previous_filters: NearbyChatFilters | None = None


class NearbySearchArguments(BaseModel):
    intent: Literal["search", "clarify", "unsupported"]
    max_walk_minutes: int | None = Field(
        default=None, strict=True, ge=1, le=60
    )
    cuisine: Literal["any", "korean", "japanese", "chinese", "mexican", "italian"] = "any"
    min_rating: float | None = Field(default=None, ge=1, le=5)





@app.post("/api/agent/nearby-restaurants")
def agent_nearby_restaurants(request: NearbyDiningRequest):
    gemini_key = os.getenv("GEMINI_API_KEY")
    if not gemini_key:
        raise HTTPException(status_code=503, detail="GEMINI_API_KEY is missing.")
    if not os.getenv("GOOGLE_MAPS_API_KEY"):
        raise HTTPException(status_code=503, detail="GOOGLE_MAPS_API_KEY is missing.")
    
    previous = request.previous_filters or NearbyChatFilters(
        max_walk_minutes=request.previous_max_walk_minutes or 15
    )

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
                        "Classify the user's request for restaurant search near Ohio Union. "
                        "Use intent='search' for a restaurant search or a clear filter update. "
                        "Use intent='clarify' if the request is too vague. "
                        "Use intent='unsupported' for reservations, payments, or a different origin. "
                        "For a search, return the complete set of search filters. "
                        "Update only the filters the user asks to change. "
                        "'Make it Japanese' changes only cuisine. "
                        "'Actually, make it five' changes only the walking limit. "
                        "'Any cuisine' sets cuisine to 'any'. "
                        "'Any rating' clears min_rating. Omit min_rating when it is unset. "
                        "If a requested cuisine is outside the supported choices, use clarify. "
                        f"Previous filters: {previous.model_dump_json()}."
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
                                                                "cuisine": {
                                    "type": "string",
                                    "enum": [
                                        "any", "korean", "japanese",
                                        "chinese", "mexican", "italian",
                                    ],
                                },
                                "min_rating": {"type": "number"},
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

        applied_filters = NearbyChatFilters(
            max_walk_minutes=arguments.max_walk_minutes,
            cuisine=arguments.cuisine,
            min_rating=arguments.min_rating,
        )
        result = nearby_restaurants(**applied_filters.model_dump())
        return {
            **result,            "applied_filters": applied_filters.model_dump(),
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
SHORTLIST_DB = Path(__file__).with_name("shortlist.sqlite3")
SAMPLE_RESTAURANT_IDS = {
    "maple-counter",
    "campus-bowl",
    "high-street-kitchen",
}


class ShortlistRequest(BaseModel):
    restaurant_id: str


def open_shortlist():
    connection = sqlite3.connect(SHORTLIST_DB)
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS shortlist (
            restaurant_id TEXT PRIMARY KEY
        )
        """
    )
    return connection


@app.post("/api/shortlist")
def save_to_shortlist(request: ShortlistRequest):
    if request.restaurant_id not in SAMPLE_RESTAURANT_IDS:
        raise HTTPException(status_code=404, detail="Sample restaurant not found.")

    with closing(open_shortlist()) as connection:
        with connection:
            cursor = connection.execute(
                """
                INSERT INTO shortlist (restaurant_id)
                VALUES (?)
                ON CONFLICT (restaurant_id) DO NOTHING
                """,
                (request.restaurant_id,),
            )

    return {
        "restaurant_id": request.restaurant_id,
        "created": cursor.rowcount == 1,
    }


@app.get("/api/shortlist")
def get_shortlist():
    with closing(open_shortlist()) as connection:
        rows = connection.execute(
            "SELECT restaurant_id FROM shortlist ORDER BY restaurant_id"
        ).fetchall()

    return {"restaurant_ids": [row[0] for row in rows]}

SAMPLE_FAVORITE = {"name": "Friday Noodle Bar", "vibes": {"quiet", "casual"}}

SAMPLE_DINING_PROFILE = [
    {
        "id": "maple-counter",
        "name": "Maple Counter",
        "walk_seconds": 150,
        "vibes": {"casual", "lively"},
        "ratings": {"alex": 4},
    },
    {
        "id": "campus-bowl",
        "name": "Campus Bowl",
        "walk_seconds": 300,
        "vibes": {"quiet", "casual"},
        "ratings": {"alex": 4},
    },
    {
        "id": "high-street-kitchen",
        "name": "High Street Kitchen",
        "walk_seconds": 302,
        "vibes": {"quiet", "casual"},
        "ratings": {"alex": 5},
    },
]


@app.get("/api/sample/recommendations")
def sample_recommendations(
    max_walk_minutes: int = Query(default=5, ge=1, le=60),
    min_alex_rating: int = Query(default=4, ge=1, le=5),
):
    matches = []
    excluded = []

    for restaurant in SAMPLE_DINING_PROFILE:
        walk_seconds = restaurant["walk_seconds"]
        over_by = walk_seconds - max_walk_minutes * 60
        alex_rating = restaurant["ratings"].get("alex")

        if over_by > 0:
            excluded.append({
                "name": restaurant["name"],
                "reason": f"Walking limit exceeded by {over_by} seconds.",
            })
            continue

        if alex_rating is None or alex_rating < min_alex_rating:
            excluded.append({
                "name": restaurant["name"],
                "reason": f"No Alex rating of {min_alex_rating} or higher.",
            })
            continue

        shared_vibes = sorted(restaurant["vibes"] & SAMPLE_FAVORITE["vibes"])
        matches.append({
            "id": restaurant["id"],
            "name": restaurant["name"],
            "walk_seconds": walk_seconds,
            "alex_rating": alex_rating,
            "shared_vibes": shared_vibes,
        })

    matches.sort(
        key=lambda row: (
            -len(row["shared_vibes"]),
            -row["alex_rating"],
            row["walk_seconds"],
        )
    )

    return {
        "favorite": SAMPLE_FAVORITE["name"],
        "max_walk_minutes": max_walk_minutes,
        "matches": matches,
        "excluded": excluded,
    }
class TasteSearchArguments(BaseModel):
    max_walk_minutes: int = Field(strict=True, ge=1, le=60)
    min_alex_rating: int = Field(strict=True, ge=1, le=5)


@app.post("/api/agent/sample-recommendations")
def agent_sample_recommendations(request: DiningRequest):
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
                        "Call recommend_from_friday_favorite. Extract the maximum "
                        "walking time in whole minutes and Alex's minimum rating "
                        "on a five-star scale. Use 5 minutes if no limit is given. "
                        "Use 4 stars if no rating is specified. Interpret "
                        "'Alex gave it five stars' as a minimum rating of 5."
                    ),
                },
                {"role": "user", "content": request.message},
            ],
            tools=[
                {
                    "type": "function",
                    "function": {
                        "name": "recommend_from_friday_favorite",
                        "description": "Rank sample restaurants using the diner's Friday favorite.",
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "max_walk_minutes": {"type": "integer"},
                                "min_alex_rating": {"type": "integer"},
                            },
                            "required": ["max_walk_minutes", "min_alex_rating"],
                        },
                    },
                }
            ],
            tool_choice="required",
        )
    except OpenAIError as error:
        print(f"Gemini taste search failed: {type(error).__name__}")
        raise HTTPException(status_code=502, detail="Gemini request failed.") from error

    tool_calls = response.choices[0].message.tool_calls if response.choices else []
    for call in tool_calls or []:
        if call.type != "function" or call.function.name != "recommend_from_friday_favorite":
            continue

        try:
            arguments = TasteSearchArguments.model_validate_json(call.function.arguments)
        except ValidationError as error:
            raise HTTPException(
                status_code=422,
                detail="Use a walking limit of 1–60 minutes and a rating of 1–5 stars.",
            ) from error

        result = sample_recommendations(
            max_walk_minutes=arguments.max_walk_minutes,
            min_alex_rating=arguments.min_alex_rating,
        )
        return {
            **result,
            "trace": {
                "tool": call.function.name,
                "arguments": arguments.model_dump(),
                "matched_count": len(result["matches"]),
            },
        }

    raise HTTPException(status_code=502, detail="Gemini returned no recommendation tool call.")

frontend_dist = Path(__file__).resolve().parent.parent / "frontend" / "dist"

if frontend_dist.is_dir():
    app.mount("/", StaticFiles(directory=frontend_dist, html=True), name="frontend")