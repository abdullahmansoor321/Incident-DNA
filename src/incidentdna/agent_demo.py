from investigator import investigate

incident = {
    "application_name": "Test Application",
    "health_url": "http://localhost:8001/health",
    "detected_at": "Demo test",
    "failure_count": 3,
    "error": "Connection refused"
}

report = investigate(incident)

print("\nInvestigation Report:\n")
print(report)