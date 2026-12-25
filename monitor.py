
import httpx
import time
from datetime import datetime


websites = [
    {
        "name": "Website A",
        "url": "http://127.0.0.1:8001/health"
    },
    {
        "name": "Website B",
        "url": "http://127.0.0.1:8002/health"
    }
]


def check_website(website):

    name = website["name"]
    url = website["url"]

    try:
        start_time = time.perf_counter()

        response = httpx.get(url, timeout=5.0)

        end_time = time.perf_counter()

        response_time = (end_time - start_time) * 1000

        if response.is_success:
            status = "UP"
        else:
            status = "DOWN"

        print(f"Website: {name}")
        print(f"Status: {status}")
        print(f"HTTP Code: {response.status_code}")
        print(f"Response Time: {response_time:.2f} ms")

    except httpx.RequestError as error:

        print(f"Website: {name}")
        print("Status: DOWN")
        print(f"Error: {error}")


def monitor_websites():

    print("\nSiteGuard Continuous Monitoring Started")

    while True:

        print("\n================================")
        print("Monitoring time:", datetime.now())

        for website in websites:
            check_website(website)
            print("--------------------------------")

        print("Next check in 10 seconds...")

        time.sleep(10)


if __name__ == "__main__":

    try:
        monitor_websites()

    except KeyboardInterrupt:
        print("\nSiteGuard Monitoring Stopped.")
