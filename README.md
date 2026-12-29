# ParkPilot AI for Europa-Park

ParkPilot estimates queue times for 35 attractions, answers questions about the park and plans a walking route around the rides you choose. The website includes the trained model. You can use it without running the notebook.

## Start on Windows

1. Open **Docker Desktop** and wait for the engine to start. Use Linux containers.
2. On this GitHub page, select **Code** and then **Download ZIP**. Extract the entire ZIP.
3. Open the extracted **ParkPilot-AI-main** folder. Double-click **Start.bat** in the same folder as `compose.yaml`.
4. Choose a mode in the pop-up window.
   - **Start without a key** lets you check waits, build an itinerary using the controls, preview the route and save trips. Leave the key field blank.
   - **Start with Gemini** also enables conversational planning and answers with sources. Enter your own Gemini API key to enable this button.
5. Keep the startup window open. The first run needs an internet connection to download the Docker images and the search model. This may take several minutes. The website opens automatically when the services are ready.

If the browser does not open after you see **ParkPilot is ready**, open [http://127.0.0.1:18510/](http://127.0.0.1:18510/) on the computer running Docker Desktop.

## Try the planner in either mode

1. Set **Date** to **15 July 2027**, **Start time** to **10:00** and **Duration** to **6 hours**.
2. Open **Rides**, select **Silver Star** and **Voltron Nevera**, choose **Only visit selected rides** and click **Apply**.
3. Select **Build itinerary**. The plan starts at the main entrance, visits Silver Star and then Voltron, and estimates a return to the entrance at **12:01**. Only these two rides are included because of the selection in step 2.
4. Select **View itinerary** to see the times and map. Select **Preview route** to play the walk. Use **Save trip** to keep the itinerary and reopen it under **History → Saved** in the same browser.

Times are local to Europa-Park. Queue forecasts use ten-minute intervals and may differ from actual waits.

## Try Gemini chat

With Gemini enabled, start a new chat and enter the following question.

> Where can I rent a stroller and what is the estimated wait for Silver Star at 10:25 on 15 July 2027?

The reply should include rental locations, a link to the park guide and a forecast of about **35.4 minutes**. Expand **Sources** to check the reference and **Tools used** to see how the answer was produced.

Gemini requires an internet connection and a valid key with available quota. The service sends relevant messages, visit details and retrieved passages to Gemini. Use anonymous examples.

## Stop the application or change modes

Double-click **Stop.bat**. This removes the application containers and keeps saved trips in the local database volume. Closing the browser alone leaves the services running. To change modes or enter a different key, run **Start.bat** again after stopping.

The launcher passes the key to the backend without writing it to a project file. Docker retains the key in the backend container configuration until that container is removed.

## Troubleshooting

- **Startup fails.** Check that Docker Desktop is running, the entire ZIP has been extracted and ports 18510, 18003 and 18001 are available. Check the internet connection, then run **Stop.bat** and retry **Start.bat**.
- **The website opens but Gemini chat fails.** Check the key and quota. Restart with a valid key or use **Start without a key** and the planning controls.

## Optional analysis and developer tools

To rerun the analysis, open the separately submitted `01_ParkPilot_Task2a_2b.ipynb` in Google Colab. In the extracted project folder, open `data` and upload **EuropaPark_Data.zip** to the Colab **Files** panel. Keep this inner ZIP compressed. Run the notebook cells in order.

For a terminal launch, open a terminal in the folder containing `compose.yaml` and run `docker compose up -d --no-build --wait --wait-timeout 600`. This starts the published images without the Windows pop-up. Open the local website above when the command finishes. Run `docker compose down` to stop.

[Visitor API](http://127.0.0.1:18003/docs) · [Prediction API](http://127.0.0.1:18001/docs) · [Frontend](app/frontend/README.md) · [Prediction service](app/backend/README.md) · [Information retrieval and agent](app/rag/README.md)
