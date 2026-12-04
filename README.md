# TableTrace

TableTrace is a full-stack dining search app for restaurants near Ohio Union
in Columbus, Ohio. It uses Gemini tool calling to turn requests like
“Find restaurants within a five-minute walk” into a validated walking limit.
The FastAPI backend filters live Google Places results by walking time.

## What to try

- Ask for restaurants within a 15-minute walk, then change the limit to 5 minutes.
- Expand the nearby search tool trace to see the walking limit Gemini passed
  and how many candidates matched.
- Open the sample-data retrieval comparison to see why ranking by quietness
  alone can recommend a restaurant outside the requested walking limit.

## Tech stack

React, TypeScript, FastAPI, Python, Gemini, and Google Places.