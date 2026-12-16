from . import daily, start, stats, tracker

routers = [start.router, tracker.router, daily.router, stats.router]
