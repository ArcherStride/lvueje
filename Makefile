# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
PY := python3

.PHONY: all fetch report clean anim reload

all: fetch report

fetch:
	$(PY) scripts/fetch_account.py
	$(PY) scripts/fetch_venues.py

report:
	$(PY) scripts/reconstruct.py
	$(PY) scripts/delta_inversion.py
	$(PY) scripts/fit_book.py
	$(PY) scripts/pnl_sim.py
	$(PY) scripts/venue_scan.py

clean:
	rm -rf results/*.txt results/*.csv figures/*.png

anim:
	manim -qh --fps 30 animation/strategy.py Strategy
	cp media/videos/strategy/1080p30/Strategy.mp4 animation/strategy.mp4
	ffmpeg -y -ss 2 -t 12 -i animation/strategy.mp4 -filter_complex "fps=8,scale=576:-2:flags=lanczos,split[s0][s1];[s0]palettegen=max_colors=128:stats_mode=diff[p];[s1][p]paletteuse=dither=bayer:bayer_scale=3" -map_metadata -1 -loop 0 animation/strategy-preview.gif

reload:
	manim -qh --fps 30 animation/reload.py Reload
	cp media/videos/reload/1080p30/Reload.mp4 animation/reload.mp4
	ffmpeg -y -ss 2 -t 12 -i animation/reload.mp4 -filter_complex "fps=8,scale=576:-2:flags=lanczos,split[s0][s1];[s0]palettegen=max_colors=128:stats_mode=diff[p];[s1][p]paletteuse=dither=bayer:bayer_scale=3" -map_metadata -1 -loop 0 animation/reload-preview.gif
