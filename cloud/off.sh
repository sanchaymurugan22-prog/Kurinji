#!/usr/bin/env bash
# Stops the AI computer. The website and all findings stay online. Start it again with setup.sh.
gcloud compute instances stop kurinji-ai --zone="${ZONE:-asia-south1-a}" --project=kurinji-india -q && echo "The AI computer is off. Only its disk still uses a little credit."
