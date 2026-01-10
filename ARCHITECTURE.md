# Architecture Documentation

---

**Note**

I've hosted both frontend and backend. You can also run it locally to verify the flow. I've added installation and deployment guide in `README.md`.

[Try Live App → https://xviz.vercel.app](https://xviz.vercel.app)

---

## Table of Contents

- My design choices and reasoning behind it **← Read**
- THE X FACTOR **← Read++** (What features actually make XRay great and a joy to use)
- Actual Data models
- API specs
- Scaling issues and my thoughts on it
- Cost estimate
- Debugging walkthrough
- AI generated summary which you can feed to AI to get quick overview, also you can find `API_QUERY_DOCUMENTION.md` which is also AI generated and outlines how to use the API, so you can feed it to LLM and get example curl requests.

---

## My thought process when creating XRAY

Since our requirement is trace non-deterministic system, our tracer has to be generic. But honestly thats not really the challenge since even though AI's response itself is non-determisnistic, we know that when given input we'll always get some output, we just need to trace that in a way that makes sense. The challenge lies in fact that the pipelines for various workflows are dynamic as such we need out Datatype to be very flexible and this leave us (forces us really) with only once choice → **JSON**.

Another thing to take into consideration when desgning this SDK is how it'll be used. All programming languages, no matter how abstract, boil down to this one simple construct → **functions** that take in some **input** and give **output**, and these smaller funcitons are chained / clubbed together to create bigger functions and so on, until we get a piece of software. So when developers will end up using our SDK to trace, he / she'll be tracking I/O of these functions individially and their I/O as whole when these functions come together to perform some task. So for each "run" of our pipeline we are tracing "steps" where at each step some "decision" is made.

Thus, again we end up arriving at industry standard terminology of tracing - **Runs**, **Steps** and **Decisions**. Only diff here is that in traditional tracing I/O has fixed type and JSON metadata is for miscellaneous stuff, but in out case metadata itself it our whole trace.

Honestly, when starting working on this SDK, to stand out, I was thinking of implementing many "magic" features to trace, like using type-inference to understand what devloper is trying to do and automatically trace the I/O, or using advanced turncation logic to shorten big data. But after much deliberation, I realized that this'll be adding too much complexity, and if something breaks, or some trace is not logged, we'll end up wasting time debugging what "magic" broke and figuring out if its a bug in business-logic or the tracer.

> So the SDK impl is **minimalist**, it just logs the I/O. Even the responsiblity of what to log is offloaded to developer. Yes, this will lead to some friction in adoption of logger in existing codebase. Developer's will have to manually add traces where they think something might break. But this is one-time dev work which will have long term benifits. On other hand, if we were to rely on SDK to magically handle tracing, we might end up logging unnecessary data, without intending to. ( We can discuss what are the CONS of a feature rich, abstraction heavy SDK on call since this doc will be too long if I get into details)

So with all this considered, we are basically forced to architect our SDK this way →

- We have **Runs**, **Steps** and **Decisions** Data model (names might differ but intention is same).
- Each has a `JSON` field for being flexible
- Since SDK need to track step_ids and run_ids, we need context manager. This varies with Programming lang, in Python its `with` keyword and using @decorators, Golang has its `Context` object, FP langs have `monads` but concept remains same.

> And that's not a bad thing. This proves that this is the optimal solution and since everyone out there will be doing it the same way, we have rich ecosystem to make use of down the line. And this avoid having to take on unecessary complexity for a tool thats supposed to complement business logic.

> But I have added some features besides logging that I think are essential:
> - **Batching** - We don't do network call evertime SDK logs something, instead we store the logs in memory and then send them to our servers in batches. This reduces network load on SDK-consumer and also saves compute cost on server since we now have to process 1 request instead of 10
> - **Error handling** - In case the logging fails, we retry 3 (configurable) number of times with exponential backoff, and on failure continue the execution with just a warning
> - **Materialized View** - We regularly run aggregation query on our DB to create and cache most quried data for faster access
> - **Automatic turncation** - If data is more than 100KB (configurable), we turncate it

---

## ✨ THE X FACTOR →

Since we decided to keep SDK simple, doesn't mean we can't do lots of interesting things with data after its logged. The thing that'll makes XRay a powerful tool ever after being simple is the **tooling developed around it**.

I made decision to use SQL tables with reference ids to connect rows and allowing Steps to have references to other Steps to model child steps isntead of using JSON structure to store whole Run as one object. This allows us to quickly and easily model and visualize flow but at same time allows us to query individual steps without having to fetch whole Run object.

> Using this powerful data model, I build **Xviz**, a visulization dashboard where you can **SEE** the actual flow of computations, data and decisions and track where things went wrong. This makes it easier to visualiz the flow isntead of using postman curl to fetch JSON response and spending time to userstand this. You can acutally try it out live since I've hosted it with real logs @ https://xviz.vercel.app


![Xviz Dashboard](docs/xviz.png)


You can also see the video I've linked here as well as share in submission to quickly overview how to use Xviz and how it'll prove a powerful tool that even non-technical people can use to quickly debug the flow.

---

## SDK Usage (Python) →

```python
import xray

xray.init(api_url="http://localhost:8000/api")

# Minimal Instrumentation - Decorator style
@xray.trace(capture_io=True)
def generate_keywords(product):
    return llm.generate(product.title)

# Full Instrumentatio - Context manager style
with xray.step("filter_candidates") as step:
    step.log_input(candidates)
    filtered = apply_filters(candidates)
    step.log_output(filtered)

# Run management
with xray.start_run("competitor_selection") as run:
    run.set_metadata({"product_id": "123"})
    # ... steps ...
```

You refer to `examples/client.py` for more detailed isntrumentaion guide.

---

## Data Models →

```
┌─────────────────────────────────────────────────────────────┐
│                           Run                                │
├─────────────────────────────────────────────────────────────┤
│  run_id: UUID                                               │
│  name: string (pipeline name)                               │
│  metadata: JSONB                                            │
│  started_at: timestamp                                       │
│  ended_at: timestamp                                         │
└───────────────────────────┬─────────────────────────────────┘
                            │ 1:N
                            ▼
┌─────────────────────────────────────────────────────────────┐
│                          Step                                │
├─────────────────────────────────────────────────────────────┤
│  step_id: UUID                                              │
│  run_id: UUID (FK → Run)                                    │
│  parent_step_id: UUID (FK → Step, nullable)                 │
│  depth: integer                                              │
│  name: string                                               │
│  input: JSONB                                                │
│  output: JSONB                                               │
│  metadata: JSONB                                             │
│  started_at: timestamp                                       │
│  ended_at: timestamp                                         │
└───────────────────────────┬─────────────────────────────────┘
                            │ 1:N
                            ▼
┌─────────────────────────────────────────────────────────────┐
│                       Decision                               │
├─────────────────────────────────────────────────────────────┤
│  decision_id: UUID                                          │
│  step_id: UUID (FK → Step)                                  │
│  candidate_id: string                                        │
│  status: "accepted" | "rejected"                            │
│  reason: string                                              │
│  score: decimal (nullable)                                   │
│  metadata: JSONB                                             │
└─────────────────────────────────────────────────────────────┘
```

---

## XRay backend →

### Ingest

**POST** `/api/ingest/batch`

```json
{
  "items": [
    {
      "type": "run",
      "run_id": "req_12345",
      "name": "competitor_selection",
      "metadata": {"product_id": "seller_001"},
      "started_at": 1704672000.0,
      "ended_at": 1704672005.5
    },
    {
      "type": "step",
      "step_id": "step_abc",
      "run_id": "req_12345",
      "parent_step_id": null,
      "name": "filter_candidates",
      "input": {"candidates": [...]},
      "output": {"filtered_count": 30},
      "metadata": {},
      "decisions": [
        {
          "candidate_id": "p001",
          "status": "accepted",
          "reason": "Meets criteria",
          "score": 4.5,
          "metadata": {}
        }
      ],
      "started_at": 1704672001.0,
      "ended_at": 1704672002.5
    }
  ]
}
```

**Response:** `{"status": "ok", "processed": 2}`

### Query

**GET** `/api/runs`
Query params: `name` (filter), `limit`, `offset`

**GET** `/api/runs/{run_id}`
Returns run with all steps.

**GET** `/api/steps/{step_id}`
Returns single step details.

**GET** `/api/steps/{step_id}/decisions`
Returns all decisions for a step with summary.

**POST** `/api/query`
Advanced filtering with operators:

```json
{
  "filters": {
    "run.name": "competitor_selection",
    "step.name": {"$contains": "filter"},
    "metrics.rejection_rate": {"$gt": 0.90},
    "metrics.accepted_count": {"$lt": 100}
  },
  "sort": {"started_at": "desc"},
  "limit": 100
}
```

**Supported operators:**
Numbers: `$gt`, `$lt`, `$gte`, `$lte`, `$eq`
Strings: `$contains`, `$eq`

**GET** `/api/stats`
Overall statistics: total runs, steps, decisions, unique pipeline names.

More detailed usage in `docs/API_QUERY_DOCUMENTAION.md`
---

## Performance and Scaling ← The real issues

> The real challenge here is not the SDK, but the **ingestion and then retention of the data**.

### Ingestion

The biggest performance bottleneck during ingestion is the DB. It takes time to write to DB and commit, while in nanosecs, it quickly start to become problem when lots of logs start comming in simultaneously. We have allivated some out this pressure by handling batching from SDK end, but we can still go one step futher.

One key insight here is that while Steps are interdependent, Runs are largely independent and self-contained. So Runs do not need to co-located. With this knowledge, we can have multiple DB instances running and we route the write request to different DBs using routing algo like round-robin or hashing on run_id. And when doing read ops, we can jsut use same logic to retrieve data from its specific DB.

```
                    ┌─────────────────────────────────────────────────────────────┐
                    │                      SDK Client                             │
                    │              (batches logs in memory)                        │
                    └─────────────────────────────┬───────────────────────────────┘
                                                  │
                                                  │ POST /api/ingest/batch
                                                  │
                                                  ▼
                    ┌─────────────────────────────────────────────────────────────┐
                    │                   API Gateway / Router                        │
                    │                                                              │
                    │  hash(run_id) % num_dbs → determines target DB               │
                    │                                                              │
                    │  Example:                                                    │
                    │    run_abc123 → hash % 3 = 1 → DB_2                         │
                    │    run_xyz789 → hash % 3 = 2 → DB_3                         │
                    └─────────────────────────────┬───────────────────────────────┘
                                                  │
                ┌─────────────────────────────────┼─────────────────────────────────┐
                │                                 │                                 │
                ▼                                 ▼                                 ▼
    ┌───────────────────────┐   ┌───────────────────────┐   ┌───────────────────────┐
    │     PostgreSQL #1     │   │     PostgreSQL #2     │   │     PostgreSQL #3     │
    │   (runs with id % 3=0)│   │   (runs with id % 3=1)│   │   (runs with id % 3=2)│
    │                       │   │                       │   │                       │
    │   ┌───────────────┐   │   │   ┌───────────────┐   │   │   ┌───────────────┐   │
    │   │  Runs Table   │   │   │   │  Runs Table   │   │   │   │  Runs Table   │   │
    │   │  Steps Table  │   │   │   │  Steps Table  │   │   │   │  Steps Table  │   │
    │   │  Decisions    │   │   │   │  Decisions    │   │   │   │  Decisions    │   │
    │   └───────────────┘   │   │   └───────────────┘   │   │   └───────────────┘   │
    └───────────────────────┘   └───────────────────────┘   └───────────────────────┘
                │                                 │                                 │
                └─────────────────────────────────┼─────────────────────────────────┘
                                                  │
                                                  ▼
                    ┌─────────────────────────────────────────────────────────────┐
                    │                     Read Requests                              │
                    │                     (same routing logic)                      │
                    └─────────────────────────────────────────────────────────────┘
```

> Key benefits:
> ● Horizontal scaling: Add more DB instances as traffic grows
> ● No cross-shard queries: Each run is self-contained, no joins needed across DBs
> ● Consistent routing: Same run_id always goes to same DB (read/write consistency)
> ● Graceful degradation: If one DB fails, only ~1/N of runs are affected

### Retention

Another problem we'll face is retention of this data. Since we are getting lots of logs, most of which will be AI output text with its reasoning, this can get big really fast. And this cause storage cost to pile up quickly.

Simple solution -
7-day hot storage (PostgreSQL) -> 30-day warm (S3) -> 90-day cold (Glacier)

---

## Debugging Walkthrough

> Scenario: A competitor selection run returns a bad match—a phone case matched against a laptop stand.

> You can just use Xviz to quickly debug the flow, but I've written programmatic / postman way to do it below:

### Step 1: Identify the problematic run

```
GET /api/runs?name=competitor_selection&limit=10
```

Find the run with the relevant `run_id` or `metadata`.

### Step 2: Inspect the final selection

```
GET /api/runs/{run_id}
```

Look at the `rank_and_select` step's output. Confirm the selected competitor is indeed a phone case.

### Step 3: Trace backward through the pipeline

Examine each step in sequence:

1. **generate_keywords** — Check the `output.keywords`. Are they relevant? If you see keywords like "phone", "mobile", "case" instead of "laptop", "stand", the LLM step failed.

2. **search_products** — Look at `output.candidate_count`. If it's very small, the search might have missed relevant products.

3. **filter_candidates** — This is the most likely culprit. Get the decisions:

```
GET /api/steps/{filter_step_id}/decisions
```

Look for:
- High rejection rate (>90%) suggests overly aggressive filters
- Check rejected items—are legitimate laptop stands being filtered out?
- Look at the `reason` field for each rejection

4. **rank_and_select** — If filtering produced good candidates but the wrong one was selected, the ranking logic is at fault.

### Step 4: Cross-reference with similar runs

Use the query API to find runs with similar characteristics:

```json
POST /api/query
{
  "filters": {
    "run.name": "competitor_selection",
    "metrics.rejection_rate": {"$gt": 0.90}
  },
  "limit": 50
}
```

If many runs have high rejection rates, the filter thresholds might need adjustment.


## Real-World Application

So I briefly founded and ran Gensnaps.com as a side project (solo dev). It was an AI SaaS that took in text prompt from user and would return a short-form video. To accomplish this there were multiple  intermediate steps, almost all of them relying on AI Generation. 

Process briefly looked like this : Get text prompt -> Generate Script -> Generate Audio -> Generate Captions -> Generate Visuals -> Render Video

This required orchestration of Multiple Audio, Image, Text and Transcripiton AI models and most steps ran in parallel. And all of them were critical, so even if one failed, it'd break whole pipeline. So intrumenting my Saas with tracer like Xray would have been really helpful when debugging failed generation. At that time, I would just go though system logs to figure things out, but if I were to retrofit it with Xray today, it'd look something like this ->

```python
import xray
from concurrent.futures import ThreadPoolExecutor, as_completed

xray.init(api_url="https://your-xray-instance.com/api")


def generate_video(user_prompt: str, user_id: str):
    """Main video generation pipeline for Gensnaps.com"""

    with xray.start_run("video_generation") as run:
        run.set_metadata({
            "user_id": user_id,
            "user_prompt": user_prompt,
            "platform": "gensnaps"
        })

        # Step 1: Generate Script
        with xray.step("generate_script") as step:
            step.log_input({"prompt": user_prompt})
            script = llm_client.generate_script(prompt=user_prompt)
            step.log_output({
                "script_text": script.text,
                "duration_estimate": script.duration_seconds
            })
            step.set_metadata({"model": "gpt-4", "tokens_used": script.tokens})

        # Parallel steps: Audio, Visuals, Captions
        with ThreadPoolExecutor(max_workers=3) as executor:
            futures = {}

            # Submit parallel tasks
            futures["audio"] = executor.submit(
                _generate_audio_step, script.text, run.id
            )
            futures["visuals"] = executor.submit(
                _generate_visuals_step, script.scenes, run.id
            )
            futures["captions"] = executor.submit(
                _generate_captions_step, script.text, run.id
            )

            # Collect results and handle failures
            results = {}
            for name, future in as_completed(futures.items()):
                try:
                    results[name] = future.result()
                except Exception as e:
                    # Log the failure - this is where Xray shines!
                    with xray.step(f"{name}_failed") as fail_step:
                        fail_step.log_output({
                            "error_type": type(e).__name__,
                            "error_message": str(e)
                        })
                    raise GenerationFailedException(f"{name} generation failed")


def _generate_audio_step(script_text: str, run_id: str):
    """Generate TTS audio for the script"""
    with xray.step("generate_audio") as step:
        step.log_input({
            "script_length_chars": len(script_text),
            "run_id": run_id
        })

        audio = tts_client.generate(
            text=script_text,
            voice="professional-male",
            format="mp3"
        )

        step.log_output({
            "duration_seconds": audio.duration,
            "sample_rate": audio.sample_rate,
            "file_size_bytes": audio.size
        })
        step.set_metadata({
            "provider": "elevenlabs",
            "voice_id": audio.voice_id
        })
        return audio


def _generate_visuals_step(scenes: list[Scene], run_id: str):
    """Generate images for each scene"""
    with xray.step("generate_visuals") as step:
        step.log_input({
            "num_scenes": len(scenes),
            "scene_prompts": [s.prompt for s in scenes]
        })

        visuals = []
        for i, scene in enumerate(scenes):
            with xray.step("generate_scene_image") as scene_step:
                scene_step.log_input({
                    "scene_index": i,
                    "prompt": scene.prompt
                })

                image = image_gen_client.generate(
                    prompt=scene.prompt,
                    style="cinematic",
                    aspect_ratio="16:9"
                )

                scene_step.log_output({
                    "image_url": image.url,
                    "generation_time_ms": image.generation_time
                })
                visuals.append(image)

        step.log_output({
            "total_images": len(visuals),
            "total_generation_time_ms": sum(v.generation_time for v in visuals)
        })
        return visuals


def _generate_captions_step(script_text: str, run_id: str):
    """Generate timed captions from script"""
    with xray.step("generate_captions") as step:
        step.log_input({"script_text": script_text})

        captions = transcription_client.sync_captions(
            text=script_text,
            format="webvtt"
        )

        step.log_output({
            "caption_count": len(captions.segments),
            "segments": [
                {
                    "start": s.start,
                    "end": s.end,
                    "text": s.text
                }
                for s in captions.segments[:5]
            ]
        })
        return captions

@xray.trace(capture_io=True)
def render_video(audio_path: str, visuals: list, captions: str):
    """Combine audio, visuals, and captions into final video"""
    video = video_renderer.compose(
        audio=audio_path,
        images=[v.path for v in visuals],
        captions=captions,
        output_format="mp4"
    )
    return video
```



## What Next?

- Handling large data such as 5000 candidates more gracefully. My current suggestion is basically turncate data and store it. Its crude and simple. But if I have better understading of how our current code handle AI I/O, if it has fixed structure, then we can intelligently sample relevant examples which would drastically reduce storage cost while less loss of queribility.
- We've went with very general structure - Basically we are relying on JSON structure to do lot of heavy lifiting, and this leads to very fragile system, since slight change in AI I/O structure will break our querying logic, which can be salvaged by adding schema versions, but a better approach would be to have fixed contract between business logic and tracer to have fixed typed structure with meaningful enums making it easier to store data and model relationships between tables.
- Current degradation strategy on SDK / server failure is to retry and if that fails, log simple warning and move on without blocking client code. We can explore posibility of storing the failed logs locally on client and then retry later, but we'll have to evaluate if the added complexity is worth it.
- I have suggest storage using hot-storage to store data and archive it in cheaper cloud later. But this again adds complexity of having to move data and keep track of it. Evaluating what is optimal time-period for log storage is needed, and then deciding if archival is even necessary or not.
- I have also mentioned taking simplified approach for SDK design and putting the burden on what to log on developer. But we can move some logic to SDK to reduce adoption friction, but we'll end up overfitting SDK to our specific use-case in that case, but that's fine since this'll be internal tool
---