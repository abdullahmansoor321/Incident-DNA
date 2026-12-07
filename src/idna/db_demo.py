from database import create_incident, resolve_incident

url = "http://localhost:8001/health"

first = create_incident("Test Application", url, 3, "Connection refused")

second = create_incident("Test Application", url, 4, "Connection refused")

print("First incident:", first)
print("Second incident:", second)

resolved = resolve_incident(url)

print("Resolved incidents:", resolved)