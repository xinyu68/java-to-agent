window = 8000
room = window - 1200 - 800
sizes = {"A1": 2600, "A2": 1100, "A4": 3200}

for chosen in [list(sizes), ["A1", "A2"], ["A4"]]:
    used = sum(sizes[key] for key in chosen)
    print(used, room - used, "可放入" if used <= room else "超出")
