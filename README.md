# ParkPilot AI for Europa-Park

ParkPilot estimates waits for 35 attractions, answers park questions and plans a visit around your priorities. You can preview the route on a map and save the itinerary.

## Start on Windows

1. Open **Docker Desktop** and wait until the engine is running.
2. On GitHub, select **Code** then **Download ZIP**. Extract the ZIP and open **ParkPilot-AI-main**. If you received **02_ParkPilot_Source.zip** instead, extract it and open **ParkPilot**. You should see **Start.bat** and **compose.yaml** together.
3. Double-click **Start.bat**.
4. Choose a startup option in the pop-up window.
   - **Start without a key** opens the planner, queue forecasts, maps and saved trips. Leave the key field blank.
   - **Start with Gemini** also enables AI chat and answers with sources. Enter your own Gemini API key to enable this button.
5. Leave the startup window open. The first run downloads the Docker images and may take several minutes. Your browser opens automatically when ParkPilot is ready.

If the browser does not open, visit [ParkPilot](http://127.0.0.1:18510/) on this computer.

## Try it

**With Gemini**, ask “Where can I rent a stroller and what is the estimated wait for Silver Star at 10:25 on 15 July 2027?” The reply combines park information with a queue forecast. Gemini needs internet access and a valid API key with available quota.

**With or without a key**, choose **Date**, **Start time**, **Duration** and **Rides**, then select **Build itinerary**. Open **View itinerary** to see the map. Select **Preview route** to follow the walk or **Save trip** to keep the plan in **History → Saved**.

## Finish or change the key

Double-click **Stop.bat** when finished. This removes the local ParkPilot containers and preserves saved trips. Run **Start.bat** again to choose a different mode or key.

The launcher passes the key to the backend through Docker Compose. It does not write the key to a project file. Docker keeps the key in the backend container configuration until that container is removed. Closing the browser alone leaves the services running.

## If something goes wrong

- **Startup stops.** Check that Docker Desktop is running Linux containers, that you extracted the entire folder and that you are online. Try **Start.bat** again.
- **The website opens but chat fails.** Run **Stop.bat**, then **Start.bat**. Check the key and Gemini quota, or select **Start without a key**.

## Optional notebook

The website uses the supplied model. To rerun the analysis, open the submitted notebook in Colab and upload `ParkPilot/data/EuropaPark_Data.zip` to the Files panel. Leave the data ZIP compressed.

## Optional links

[Visitor API](http://127.0.0.1:18003/docs) · [Prediction API](http://127.0.0.1:18001/docs)
