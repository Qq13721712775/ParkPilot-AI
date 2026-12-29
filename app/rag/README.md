# Europa-Park knowledge base and retrieval

## Scope and sources

The collection supports English visitor enquiries and trip planning for the 35 attractions in the wait-time dataset. It covers more than queue estimates. A visitor can look up transport, lockers, admission, food, accessibility, VirtualLine and family services without requesting an itinerary.

The [source register](sources.csv) lists the title, URL, review date, attraction key where applicable, aliases, topics and text digest for each file in [knowledge_base](knowledge_base). The English notes summarise public information from Europa-Park. They are paraphrases. Use the page links for direct verification.

| Source type | Pages checked | English documents | Passages |
| --- | ---: | ---: | ---: |
| Attraction pages in English | 35 | 35 | 140 |
| Corresponding attraction pages in German | 35 | 0 | 0 |
| Visitor guides, notices and services in English | 31 | 31 | 99 |
| Total | 101 | 66 | 239 |

The [page checks](source_checks.csv) record the official URLs, HTTP status, review date and SHA-256 digest of each fetched page. The collection was reviewed on 27 December 2026. The attraction checks matched page identities to the park directory and cross-checked ride restrictions, seasons and published durations across language versions. The German pages serve as a second check. Indexing both languages would duplicate much of the information.

Each attraction has separate passages for its description and location, rider requirements, operating seasons and safety information. A child's minimum age, height and accompaniment rules stay together. Service guides use one passage per topic. A notice about [Euro-Mir](https://www.europapark.de/en/theme-park/goodbye-euro-mir) shares its ride key with the attraction page and has its own citation ID.

## Indexing and search

The implementation follows the indexing and query pipelines in the SWE402 Week 11 lecture and tutorial.

1. `TextFileToDocument` reads each reviewed UTF-8 note. `DocumentSplitter` separates paragraphs using `split_by="passage"`, a length of one and zero overlap. The topic boundaries keep related conditions together. The indexer checks file digests and rejects duplicate text or IDs.
2. `SentenceTransformersDocumentEmbedder` encodes the passages using `sentence-transformers/all-MiniLM-L6-v2`. The writer stores 384-dimensional unit vectors, text and source metadata in a persistent Chroma collection named `europa_park`. Stable IDs such as `ride-79-season` allow an updated note to replace its earlier entry.
3. `SentenceTransformersTextEmbedder` encodes a query with the same model. `ChromaEmbeddingRetriever` retrieves candidates by cosine similarity. Larger scores indicate closer matches. The score measures similarity to the search text, which can be an expanded query or one clause.
4. Guided search recognises aliases and small spelling variations. For comparisons it searches within each attraction and reserves a result per named ride when space allows. Topic cues help separate a ride's height restriction from its track height. For general enquiries, common visitor terms expand the query and distinctive matching words help rank the guides. Multiple independent requests can be searched separately. These adjustments can change the order while leaving the reported cosine values unchanged.

## Running the checks

Use Python 3.12 in an isolated environment. Run the following commands from this directory.

```text
python -m pip install -r requirements.txt
python index_park.py
python demo.py
python retrieve.py "Can a six-year-old child who is 115 cm tall ride ARTHUR and Pegasus alone?"
python check_retrieval.py
```

The first model download needs internet access. For an offline run, set `EP_MODEL` to a local copy of the same model. `EP_CHROMA` optionally selects a separate index directory. Rebuild the index after reviewing any changes and updating the register. Keep a separate collection for experiments.

## Local retrieval API

From the same directory, run `python -m uvicorn api:app --host 127.0.0.1 --port 8003`. Open [Swagger UI](http://127.0.0.1:8003/docs#/default/retrieve) and select **Try it out** followed by **Execute**. Change the question to search another topic.

The request to `POST /retrieve` accepts a question and an optional `top_k` limit from 1 to 40, with a default of three. Each match includes a passage ID, title, cosine similarity, text and official URL. The endpoint returns evidence for a later answer generation step.

## Retrieval results

A question counts as complete at rank K only when **all** designated passages appear among the first K results. A comparison needing three different rides earns no credit for finding only two. [Detailed results](retrieval_checks.csv) include the question, required IDs, retrieved IDs, similarity scores and separate completeness flags at ranks three and five. [Worked examples](examples.json) include the retrieved text and URLs.

| Question group | Questions | Semantic top 3 | Guided top 3 | Semantic top 5 | Guided top 5 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Four checks per attraction | 140 | 140 | 140 | 140 | 140 |
| Development examples | 24 | 22 | 24 | 23 | 24 |
| Alternative wording | 40 | 31 | 40 | 33 | 40 |
| Additional development cases | 24 | 20 | 24 | 22 | 24 |
| Final wording check | 28 | 24 | 28 | 27 | 28 |
| Total | 256 | 237 | 256 | 245 | 256 |

The first 228 cases cover the directory and guide development. The final 28 were written after the last retrieval changes and run separately as a group in the same test script. All cases were designed against this collection. They give a repeatable check of evidence coverage on known topics. They do not measure performance on arbitrary conversations, the relevance of every result or the correctness of a generated answer.

## Answer generation and evaluation

Run `python start_qa.py` from this directory and enter the key privately at the local prompt. Alternatively, supply GOOGLE_API_KEY or GEMINI_API_KEY through the server environment. Keep credentials outside the project. The [question answering service](http://127.0.0.1:8003/docs#/default/qa) includes both POST /retrieve and POST /qa. Run only one instance against a given index. No key is needed to run the passage search. Restart the server after changing the code or configuration.

Send a JSON object containing a single English question. The service transmits that question and the selected passages to Google for generation. Do not include personal identifiers. The response lists the answer, cited passages with official URLs, model name and retrieved IDs. Each call is independent.

The query stage builds on the Week 11 lecture, steps 7–12, and the Week 11 tutorial, steps 5–6. It retrieves up to ten candidates for ordinary questions and expands the set for distinct clauses and larger comparisons. The Haystack ChatPromptBuilder combines the question and candidate passages with instructions to restrict claims to the evidence. FallbackChatGenerator tries the configured Gemini models in order. Each response must supply a statement, passage ID and supporting excerpt per claim.

The application checks the excerpt against the passage, rejects invalid IDs and unexpected numbers, and attaches source URLs from the register. When a single explicit age and height are recognised, the application calculates the threshold decision from the cited requirements. It can also identify an explicitly unreported ride duration. An unsupported question can return an empty source list. A failed generation request returns an HTTP error. These checks cannot prove that every paraphrase follows logically from its citation.

Run `python -m unittest -v test_qa` for offline checks. Run `python evaluate.py` against the live service to regenerate [results](evaluation/results.csv) and [responses](evaluation/responses.json). This makes 20 generation requests before any retries. It replaces the saved evaluation after a complete run. The [test cases](questions.psv) contain expected facts and passage IDs for scoring only. Neither the service nor the model receives this answer key.

Each of the ten questions has a second wording. Check the retrieved IDs, source text, titles, links and expected citation coverage automatically. Review the answer content against the required facts separately. The price question has no supporting passage and is excluded from evidence retrieval denominators. See the [recorded answers](evaluation/responses.json) for the recorded run. A later run can differ in wording and source order.

## Use in the application

- Retain passage IDs and source URLs with each response. Check what each passage actually supports before citing it. Related matches alone do not establish a claim. A list of rides that offer Single Rider access cannot establish availability on the day.
- Use dated operating notices alongside general ride information. Distinguish seasonal availability from a live operating status. Poppy Towers has no published duration in the reviewed attraction note. Keep any planning allowance separate from official facts.
- Use the prediction service for future waits. The visitor guides explain operating rules. A planning request may require both inputs.
- The agent uses conversation context. Verify the selected tools and source references with the separate dialogue evaluation.

## Visitor agent and history

The visitor agent uses the same index as the question answering service. Keep the project layout. The planner reads the checked attraction register and walking matrix under `attractions` and demand groups in `data/Tables/13_ride_groups.csv`. To move the data, set `PARKPILOT_ROOT` to the project root.

1. Start the [wait model API](../backend/README.md) on port 8001. The agent sends batches to `http://127.0.0.1:8001/predict`. Set `PREDICTION_URL` to change the endpoint.
2. Start MongoDB locally. The defaults are `mongodb://127.0.0.1:27017` and database `europa_park`. Use `MONGODB_URI` and `PARKPILOT_DB` to override them.
3. In this directory install the packages in `requirements.txt` and run `python start_qa.py`. Keep the key private. Use one server worker for local use. Open [Swagger](http://127.0.0.1:8003/docs#/Agent/ask). GET /health checks MongoDB connectivity and indicates whether a key is configured. It does not test provider availability.
4. POST /ask accepts `{"text":"I only have six hours."}`. For the next message send the returned `session_id` alongside `text` from the same browser. Keep the anonymous cookie. Omitting the session ID starts a separate chat. A new chat does not remove bookmarks. Use a unique `request_id` per message and reuse that ID for a retry of the same payload.

The server sends English messages, limited recent context and visit details to Gemini for tool selection. Factual enquiries may also transmit the question and relevant park passages. Use anonymous examples. History is stored locally in MongoDB until deleted. The cookie expires after 30 days. This setup is intended for a local demonstration.

| Request | Behaviour |
| --- | --- |
| POST /ask with action draft | Update controls without a forecast. Send a complete selection in must. Clear a list with [] or a time with null. |
| POST /ask with action update | Apply the draft or supplied controls once. Missing information appears in pending. |
| POST /ask with action save | Bookmark the current completed version. A repeat returns the same ID. |
| POST /ask with action new | Create a separate conversation. |
| GET /history | List recent conversations and saved trips for the current browser. |
| GET /history/recent/{session_id} | Load the conversation, active draft and its turns. |
| GET /history/saved/{saved_trip_id} | Read a saved snapshot without forecasting again. |
| DELETE /history/{kind}/{entry} | Remove one recent conversation or one bookmark from the current browser. |

Example for the visit controls

```json
{"action":"update","controls":{"day":"2027-07-15","start":"10:00","duration":360,"must":[86],"optional":[70],"water_free":true,"only":false}}
```

Set `only` to true to restrict a visit to selected attractions. Use `start` with `"opening"` or a local HH:MM time. Duration is in minutes. Other supported fields are listed in [dialogue.py](visitor/dialogue.py). Use the answer before presenting any actions. An information reply can have a null itinerary while a previous route remains in the conversation.

Run `python -m unittest -v test_visits` against the local services. Run `python evaluate_agent.py` for live English conversations, including provider calls that can use quota. Both create and remove their own disposable sessions. The latter writes [anonymous answers](evaluation/agent_cases.csv) after a complete passing run. Run `python replay.py` to regenerate the [historical route simulation](evaluation/itinerary_replay.csv) from the Task 2a export and prediction API. Generate `data/Processed_Data/EuropaPark_clean.csv.gz` with the notebook before running the simulation.
