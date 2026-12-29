# ParkPilot AI for Europa-Park

## Run locally

Start the prediction service on port 8001 and the visitor API on port 8003 with MongoDB available. See the backend and rag directories for the service setup. Keep the Gemini key in the visitor API environment.

Run `node server.mjs` from this folder with Node.js 22.12 or later. Open http://127.0.0.1:8510 in the browser. The compiled site is included in dist. The server accepts API_URL, MODEL_URL, PORT and HOST as environment variables for other local configurations.

## Rebuild

Run `pnpm install --frozen-lockfile` followed by `pnpm build`. Reload the site after changing files in src.

## Check the visitor flow

1. Ask "I only have six hours." Give the date and start time in a second message. Expect a question about favourite rides. Select Maximise rides.
2. Ask "What is Silver Star like?" Check the source, then say "Add it to my plan." Check that Silver Star becomes a requested stop and the date and time remain unchanged.
3. In a new chat, select 15 July 2027, 10:00 and 6 hours. Select Silver Star and Voltron and choose Only visit selected rides. Build the itinerary. Check that it contains exactly two stops, the return journey and an explanation of spare time.
4. Save the trip. Start a new chat and reopen the snapshot under History > Saved. Compare its times with the original. Use History > Recent to resume the conversation.
5. Check the waits for Atlantica and Silver Star on 15 December 2027 at noon. Expect the seasonal restriction for Atlantica and a separate estimate for Silver Star.

History belongs to the current browser session. Clearing site data or switching browsers can make previous entries inaccessible. The chat uses the agent for language and tool selection. The trip summary and timings use the computed schedule directly. Queue estimates refer to historical patterns at the expected arrival slot, in local park time.

## Interactive map

Explore rides opens the full register. Use the list or choose a marker. Visit details appear in local park time. Adding a ride changes the draft. Use Build itinerary or Update itinerary to calculate a route. Saved snapshots use the times recorded when the trip was saved.

View itinerary opens the walking route. The numbered stops follow the agent's order. Preview route animates the walk, including the return to the main entrance. Playback compresses each leg into a few seconds. Use the slider, pause, speed and step buttons, drag the map or zoom in. Back to chat preserves the conversation.

The illustrated map gives orientation only. Markers are offset for readability. Leader lines point to the registered attraction locations. The route uses nearby pedestrian access points. Actual entrances, closures and accessible routes may differ.

Geometry and paths © OpenStreetMap contributors, licensed under ODbL 1.0. See https://www.openstreetmap.org/copyright and the project source notes for the attraction coordinates. The derived geometry is distributed in src/park.json. The site uses the local file without contacting a tile server.

To rebuild, download the public extract from https://api.openstreetmap.org/api/0.6/map?bbox=7.7154,48.2603,7.7310,48.2720 as park.osm and run python build_map.py park.osm in this folder. The script checks every unordered pair against Walking_distances_m.csv with a two-metre tolerance. Review any network updates before replacing the map.