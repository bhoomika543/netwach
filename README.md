# NetWatch

NetWatch is a Flask-based Computer Networks mini project that checks the
network connection of the computer running the app. It finds the default IPv4
gateway, pings the local router, resolves `google.com`, measures response-time
variation, and tests download/upload throughput using Cloudflare's public speed
test endpoint. Results and readable recommendations are saved to SQLite.

> **Use note:** Speed tests transfer data to Cloudflare (up to 5 MB downloaded
> and 2 MB uploaded per run). Run the app locally and only test networks you
> are authorized to use. The measurements are estimates and can vary with
> Wi-Fi quality, other traffic, the ISP, and the test server.

## What the project demonstrates

- **Flask and web applications**
  1. Flask is a lightweight framework for building web applications with Python.
  2. A web application receives requests from a browser and sends back responses.
  3. Flask connects NetWatch's pages and API routes to its Python network checks.
  4. HTML, CSS, and JavaScript display results and update the page.
- **Routing and DNS**
  1. A router forwards packets between the local network and other networks.
  2. The default gateway is the next hop for destinations outside the local network.
  3. DNS translates a name such as `google.com` into an IP address.
  4. NetWatch checks the route to the gateway and asks the system resolver for a DNS address.
- **Bandwidth and speed testing**
  1. Bandwidth describes how much data a connection can transfer over time.
  2. A speed test measures bytes transferred and divides by elapsed seconds.
  3. Download and upload are measured separately because traffic flows in both directions.
  4. Latency is response time; jitter describes variation in response time.
- **Testing**
  1. Tests check that functions behave as expected for known inputs.
  2. Unit tests can replace network calls with predictable examples.
  3. This makes failures repeatable without depending on the live internet.
  4. Tests help catch regressions when code changes.
- **Databases and APIs**
  1. SQLite stores results on disk in a small relational database.
  2. Each test record includes a timestamp, measurements, and diagnostic findings.
  3. An API gives the browser a consistent way to start tests and retrieve results.
  4. JSON is used for interactive API responses, while CSV is useful in spreadsheets.
- **Asynchronous web operations**
  1. Network tests can take longer than a normal page request.
  2. A background thread lets Flask return while the checks continue.
  3. The browser polls a status endpoint and displays progress for each step.
  4. When work finishes, the page displays the result without a manual refresh.
- **Data visualization**
  1. A table shows precise values for each individual test.
  2. Chart.js line graphs help show trends across many tests, with a built-in SVG fallback if the CDN is unavailable.
  3. Speed, latency, and packet-loss charts can reveal changes over time.
  4. Repeated tests under similar conditions make comparisons more meaningful.
- **Documentation and presentations**
  1. Documentation gives another person a reliable way to install and run the project.
  2. A demo plan helps present the same main features every time.
  3. Viva practice helps explain design choices instead of only memorizing code.
  4. Clear explanations show how the networking concepts connect to the implementation.

## Requirements

- Python 3.10 or later
- `pip`
- A network connection for DNS and Cloudflare speed tests
- Windows, macOS, or Linux
- The `ping` utility; Linux also needs the `ip` command to read its route table

The Windows gateway check runs the requested `route print -4` command. Linux
uses `ip route show default`; macOS uses `route -n get default`. The gateway
ping is an ICMP check and can be blocked by a router even when internet access
works.

## Installation

### Windows PowerShell

```powershell
git clone https://github.com/bhoomika543/netwach.git
cd netwach
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python app.py
```

### macOS or Linux

```bash
git clone https://github.com/bhoomika543/netwach.git
cd netwach
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python app.py
```

Open <http://127.0.0.1:5000> in a browser. Choose **Live test** to check the
network of the machine running NetWatch, or **Demo simulation** to explore
realistic sample scenarios without making network probes. Demo readings are
synthetic, labeled as simulations, and saved in history separately from live
measurements. The development server binds to
localhost and is intended for a classroom demonstration, not production
hosting. Stop it with `Ctrl+C`.

The SQLite file is created automatically at `instance/netwatch.sqlite3`.
Override its location with `NETWATCH_DATABASE_PATH` if needed. No database
server or separate schema setup is required.

## Deploy on Render

The repository includes a Render Blueprint in `render.yaml`. To deploy it:

1. Sign in to Render and choose **New → Blueprint**.
2. Connect the `bhoomika543/netwach` GitHub repository and deploy the Blueprint.
3. Render installs the dependencies and starts the app with Gunicorn. Open the
   service URL when the deployment is healthy.

The free service uses ephemeral storage, so SQLite history can be lost when
Render restarts or redeploys the app. For persistent history, attach a Render
disk and set `NETWATCH_DATABASE_PATH` to a database file on its mount path.

NetWatch measures the network of the machine running the service, not the
visitor's device. On Render, gateway and ping checks may be unavailable or
blocked; use a local installation when you need to test your own computer's
network. The app is configured for one Gunicorn worker because its active-test
lock is process-local.

## Demo steps

1. Start the server and open `http://127.0.0.1:5000`.
2. Enter a planned speed such as `100` Mbps and click **Start test**.
3. On the live test page, watch the gateway, ping, DNS, latency, download,
   upload, and diagnosis steps update.
4. Review the measured metrics and suggestions after completion.
5. Open **Test history** to see saved rows and line graphs.
6. Click **Export CSV** to download the records, or **Clear history** to remove
   them after confirming.
7. Try invalid inputs such as `0`, `-5`, text, or a value above 10,000 Mbps;
   the server rejects them instead of starting a test.
8. Start two requests close together; the second is rejected with HTTP 409
   while a test is running.

## API reference

All API routes return JSON except the CSV export route.

| Method and path | Purpose |
| --- | --- |
| `POST /api/test/start` | Start a test with JSON `{"planned_speed": 100}`. Returns `202`; invalid input returns `400`, and a second active test returns `409`. |
| `GET /api/test/status` | Read current state, progress percentage, step details, and final measurements. |
| `GET /api/history` | Retrieve the latest saved results. Optional `?limit=20`; the maximum is configured in `config.py`. |
| `DELETE /api/history` | Delete all saved test results and return the deleted-row count. |
| `GET /api/history/export` | Download the latest saved results as a CSV file. |

Example:

```bash
curl -X POST http://127.0.0.1:5000/api/test/start \
  -H "Content-Type: application/json" \
  -d '{"planned_speed": 100}'
curl http://127.0.0.1:5000/api/test/status
curl http://127.0.0.1:5000/api/history
```

The start endpoint accepts either JSON or standard form data. The homepage uses
the form route and redirects to the live progress page after a successful start.
To start a simulation through the API, include `"mode": "simulation"` and an
optional `"scenario"` of `"healthy"`, `"congested"`, `"unstable"`, or `"dns"`.

## How measurements work

- **Gateway:** reads the system's IPv4 default route and displays its next-hop
  address. A missing route is reported as a diagnostic rather than crashing the
  web application.
- **Ping:** sends the configured number of ICMP echo requests to the gateway.
  Replies containing `TTL=` (or the lowercase equivalent on Linux) count as
  received packets. The result includes packet loss and average reply time when
  available.
- **DNS:** runs `socket.gethostbyname("google.com")` in a bounded child process.
  The process and resolver have timeouts, so a slow resolver will not hold the
  web request open forever.
- **Latency and jitter:** sends small HTTP requests to Cloudflare's speed-test
  endpoint. Latency is the mean request duration; jitter is the mean absolute
  difference between adjacent successful durations. Failed samples determine
  the HTTP sample packet-loss percentage. History charts use Chart.js when it
  can load; simple local SVG graphs keep history visualizations available offline.
- **Download and upload:** a child Python process uses `urllib` with a
  `User-Agent` and network timeout. Throughput is calculated as
  `transferred_bytes * 8 / elapsed_seconds / 1,000,000`, giving Mbps.
- **Diagnosis:** configured thresholds in `config.py` are applied to the
  measured result. A threshold is a learning aid, not proof that an ISP is at
  fault.

The child process keeps potentially slow network calls away from the Flask
request worker. The Flask app also runs the overall test on a background
thread so the browser can poll for live progress.
The single-test lock is process-local, so run one Flask process for this
classroom version. State-changing browser requests are restricted to the
same-origin app.

## Configuration

All project limits and thresholds are centralized in `config.py`, including:

- Minimum and maximum planned speed
- Maximum HTTP request size
- Command, DNS, HTTP, and child-process timeouts
- Ping count and per-ping timeout
- Download, upload, and latency sample sizes/count
- The maximum number of concurrent tests (one)
- History and CSV export row limits
- Diagnostic thresholds for speed, latency, jitter, and packet loss

Edit these values to experiment. Keep speed-test transfer limits modest for a
classroom demo, because each run sends and receives data over the internet.

## Running the tests

The unit tests use Python's standard `unittest` library. Network calls are
mocked, so running the tests does not ping a router or contact Cloudflare.

```bash
python -m unittest discover -s tests -v
```

The tests cover planned-speed validation, API behavior, the single-test rule,
gateway parsing, ping parsing, DNS outcomes, speed calculations and failures,
diagnostic rules, and SQLite history operations.

## Project layout

```text
netwach/
├── app.py                  # Flask pages and REST API
├── config.py               # Limits and configurable thresholds
├── database.py             # SQLite schema and history helpers
├── diagnostics.py          # Test orchestration and diagnostic rules
├── network.py              # Gateway, ping, DNS, and Cloudflare probes
├── test_manager.py         # One background test and live status
├── requirements.txt
├── templates/
│   ├── index.html
│   ├── test.html
│   └── history.html
├── static/
│   ├── style.css
│   ├── test.js
│   └── history.js
└── tests/
    ├── test_app.py
    ├── test_database.py
    ├── test_diagnostics.py
    └── test_network.py
```

## Viva questions and answers

1. **What is Flask?**

   Flask is a Python web framework that maps URLs to Python functions. Those
   functions process requests and return HTML, JSON, or files. It is
   intentionally small, which makes the request/response flow easy to learn.

2. **What happens when the user starts a test?**

   The browser submits the planned speed. Flask validates it, asks the test
   manager to start a background worker, and redirects to the progress page.
   The page then reads `/api/test/status` until the worker finishes.

3. **What is a default gateway?**

   It is the router address a computer uses to send packets outside its local
   subnet. NetWatch reads the operating system's route table to find the IPv4
   default route and its next hop.

4. **Why does NetWatch ping the gateway?**

   Ping sends ICMP echo requests and checks for echo replies. A reply is a
   quick indication that the local router can be reached. Some routers block
   ICMP, so no reply alone does not prove that internet service is down.

5. **How is a successful ping identified?**

   NetWatch counts replies containing a TTL field, case-insensitively. It
   compares the received count with the configured sent count to estimate
   packet loss and extracts reply-time values when the operating system prints them.

6. **What does DNS do?**

   DNS maps a human-readable hostname to an IP address. NetWatch asks Python's
   `socket.gethostbyname` system resolver to look up `google.com`. A failed
   lookup can indicate resolver trouble, but it does not identify the exact cause.

7. **What is the difference between bandwidth and throughput?**

   Bandwidth is the theoretical or provisioned capacity of a link. Throughput is
   the data rate actually achieved during a measurement. NetWatch reports
   observed throughput, not a guaranteed maximum.

8. **How is download speed calculated?**

   NetWatch requests a known number of bytes from Cloudflare and measures the
   elapsed time. It multiplies bytes by eight to convert to bits and divides by
   seconds and one million to report decimal Mbps.

9. **How is upload speed measured?**

   NetWatch sends a bounded random payload to Cloudflare's upload endpoint.
   It divides the payload bits by the elapsed request time. The measurement
   includes network conditions and server response time, so it is an estimate.

10. **What is latency?**

    Latency is the time between sending a request and receiving its response.
    NetWatch uses several small HTTP requests to Cloudflare and averages their
    durations. Lower latency is especially useful for interactive applications.

11. **What is jitter?**

    Jitter describes changes in latency from one sample to the next. NetWatch
    calculates the mean absolute difference between adjacent successful
    measurements. High jitter can make voice or video feel inconsistent.

12. **What does packet loss mean in this project?**

    Gateway packet loss is the share of ICMP pings without a TTL reply.
    Speed-test packet loss is the share of small HTTP latency requests that
    failed. These are separate observations and should not be confused with a
    full measurement of every packet on the internet path.

13. **Why use a background thread?**

    A speed test can take longer than a normal web request. A background thread
    lets Flask respond quickly while the measurements continue. The browser
    polls the status API to show incremental progress.

14. **How does NetWatch prevent two tests from running together?**

    The test manager protects its active flag with a thread lock. A start
    request checks that flag before creating a worker. If a test is active,
    Flask returns HTTP 409 instead of starting another one.

15. **What is an API?**

    An API is a defined interface that lets software exchange data. NetWatch's
    routes start a test, report status, and manage history. The browser receives
    structured JSON rather than parsing a human-oriented page.

16. **Why use SQLite?**

    SQLite stores structured records in a local file and needs no separate
    database server. It is suitable for a small demo and keeps each test's
    timestamp, measurements, and diagnostic findings between app restarts.

17. **Why support CSV export?**

    CSV is a simple tabular format that spreadsheet tools can open. It lets a
    student inspect or graph measurements outside NetWatch. The export route
    uses Python's `csv` module to quote values safely.

18. **What is the purpose of unit tests?**

    Unit tests check small pieces of behavior with repeatable inputs. NetWatch
    mocks network and command results, so tests work without an internet
    connection. They help catch accidental changes to parsing and rules.

19. **Why visualize history?**

    A graph makes trends easier to notice than a list of individual values.
    Speed, latency, and loss can change at different times. Repeating tests
    under similar conditions makes the comparison more useful.

20. **What are the limitations of this mini project?**

    A single Cloudflare test endpoint cannot represent every route or service.
    ICMP may be blocked, Wi-Fi and background traffic affect results, and the
    speed test transfers only a bounded sample. The app is designed as a
    local, single-process classroom demonstration, not a production monitoring service.
