import httpx

url = "http://localhost:8001/health"

response = httpx.get(url)

print(response.status_code)
print(response.json())