#!/usr/bin/env bash
# Puts all of Kurinji on the internet. Run it in Google Cloud Shell. It is safe to run it again: it then only updates.
#   Firebase        login, database and website
#   Google Cloud    one computer that runs the animal AI, the library search (RAG), the chat and the voice, day and night
set -euo pipefail
P=kurinji-india; REGION=asia-south1; ZONE=${ZONE:-asia-south1-a}; VM=kurinji-ai; SIZE=${SIZE:-e2-standard-4}
HERE=$(cd "$(dirname "$0")/.." && pwd); ZIP=$HOME/kurinji-private.zip
say() { printf '\n\033[1;32m%s\033[0m\n' "$*"; }
stop() { printf '\n\033[1;31mSTOPPED: %s\033[0m\n' "$*"; exit 1; }
api() { curl -sS -X "$1" "$2" -H "Authorization: Bearer $(gcloud auth print-access-token)" -H "x-goog-user-project: $P" -H 'Content-Type: application/json' ${3:+-d "$3"}; }

say "[1 of 7] Checking the project and the free credit"
gcloud config set project $P -q 2>/dev/null
gcloud projects describe $P --format='value(projectId)' >/dev/null 2>&1 || stop "This Google account does not own $P. At the top right, switch to the account that made the Firebase project."
if [ "$(gcloud billing projects describe $P --format='value(billingEnabled)' 2>/dev/null)" != "True" ]; then
  A=$(gcloud billing accounts list --filter=open=true --format='value(name)' | head -1)
  [ -n "$A" ] || stop "Start the free trial first: https://console.cloud.google.com/freetrial"
  echo "Your billing account: $(gcloud billing accounts describe "$A" --format='value(displayName)')"
  echo "The AI computer uses the free credit of this account. Without credit, it would cost real money."
  read -rp "Connect it to the project $P? Type yes: " OK
  [ "$OK" = yes ] || stop "Nothing was connected."
  gcloud billing projects link $P --billing-account="${A#billingAccounts/}" -q >/dev/null
fi

say "[2 of 7] Switching on the Google services (1 to 2 minutes)"
gcloud services enable compute.googleapis.com firestore.googleapis.com identitytoolkit.googleapis.com firebase.googleapis.com \
  firebasehosting.googleapis.com firebaserules.googleapis.com iam.googleapis.com -q

say "[3 of 7] Database and login"
gcloud firestore databases describe --database='(default)' >/dev/null 2>&1 ||
  gcloud firestore databases create --database='(default)' --location=$REGION --type=firestore-native -q >/dev/null
echo "The database is ready."
C=https://identitytoolkit.googleapis.com
api GET $C/admin/v2/projects/$P/config | grep -q '"name"' || api POST $C/v2/projects/$P/identityPlatform:initializeAuth '{}' >/dev/null
R=$(api PATCH "$C/admin/v2/projects/$P/config?updateMask=signIn.email,client.permissions.disabledUserSignup" \
  '{"signIn":{"email":{"enabled":true,"passwordRequired":true}},"client":{"permissions":{"disabledUserSignup":true}}}')
if echo "$R" | grep -q '"error"'; then
  echo "$R" | grep '"message"' || true
  echo "Please switch it on by hand: Firebase, Security, Authentication, Get started, Email/Password, Enable, Save."
  read -rp "Press Enter when that is done: " _
else
  echo "Login with a password is on. Strangers cannot make their own login."
fi

say "[4 of 7] The website and the security rules"
FB="npx --yes firebase-tools@16"; cd "$HERE"
$FB deploy --only firestore:rules,hosting --project $P --non-interactive || { $FB login --no-localhost; $FB deploy --only firestore:rules,hosting --project $P; }

say "[5 of 7] The AI computer"
S=kurinji-station@$P.iam.gserviceaccount.com
gcloud iam service-accounts describe $S >/dev/null 2>&1 || { gcloud iam service-accounts create kurinji-station --display-name='Kurinji AI computer' -q; sleep 10; }
for ROLE in roles/datastore.user roles/firebaseauth.admin; do
  gcloud projects add-iam-policy-binding $P --member=serviceAccount:$S --role=$ROLE --condition=None -q >/dev/null
done
gcloud compute networks describe default >/dev/null 2>&1 || gcloud compute networks create default --subnet-mode=auto -q
gcloud compute firewall-rules describe kurinji-ssh >/dev/null 2>&1 ||
  gcloud compute firewall-rules create kurinji-ssh --network=default --allow=tcp:22 --source-ranges=35.235.240.0/20 --target-tags=kurinji -q >/dev/null
gcloud services enable iap.googleapis.com -q
STATE=$(gcloud compute instances describe $VM --zone=$ZONE --format='value(status)' 2>/dev/null || true)
if [ -z "$STATE" ]; then
  [ -f "$ZIP" ] || stop "Upload kurinji-private.zip first: the three dots at the top right of this window, then Upload. Then run the same line again."
  gcloud compute instances create $VM --zone=$ZONE --machine-type=$SIZE --image-family=debian-12 --image-project=debian-cloud \
    --boot-disk-size=60GB --boot-disk-type=pd-balanced --service-account=$S --scopes=cloud-platform --tags=kurinji -q
elif [ "$STATE" != RUNNING ]; then
  gcloud compute instances start $VM --zone=$ZONE -q
fi
on() { gcloud compute ssh $VM --zone=$ZONE --tunnel-through-iap -q --command="$1" 2> >(grep -v 'NumPy\|increase the performance\|^$' >&2); }
echo "Waiting for it to wake up"
for I in $(seq 30); do on true 2>/dev/null && break; [ "$I" = 30 ] && stop "The AI computer does not answer. Run the same line again."; sleep 8; done

say "[6 of 7] Copying your findings and keys, and installing the AI (10 to 20 minutes the first time)"
if [ -f "$ZIP" ]; then gcloud compute scp "$ZIP" $VM:/tmp/kurinji-private.zip --zone=$ZONE --tunnel-through-iap -q && rm -f "$ZIP"; fi
gcloud compute scp "$HERE/cloud/station.sh" $VM:/tmp/station.sh --zone=$ZONE --tunnel-through-iap -q
on "sudo systemctl reset-failed kurinji-setup 2>/dev/null; sudo systemctl is-active -q kurinji-setup || { sudo rm -f /var/log/kurinji-setup.log /opt/kurinji/RESULT; sudo install -m 755 /tmp/station.sh /usr/local/bin/kurinji-setup && sudo systemd-run -q --unit=kurinji-setup bash -c 'kurinji-setup > /var/log/kurinji-setup.log 2>&1; echo \$? > /opt/kurinji/RESULT'; }"
SEEN=0
while :; do                                         # the work goes on there, even if this window is closed
  OUT=$(on "sudo tail -n +$((SEEN + 1)) /var/log/kurinji-setup.log 2>/dev/null; echo; echo \"@@\$(sudo cat /opt/kurinji/RESULT 2>/dev/null)\"" || true)
  END=$(printf '%s\n' "$OUT" | grep '^@@' | tail -1 || true); TEXT=$(printf '%s\n' "$OUT" | sed '/^@@/d' | sed '$d')
  if [ -n "$TEXT" ]; then printf '%s\n' "$TEXT"; SEEN=$((SEEN + $(printf '%s\n' "$TEXT" | wc -l))); fi
  [ "${END:-@@}" != "@@" ] && break
  sleep 10
done

say "[7 of 7] The result"
[ "$END" = "@@0" ] || stop "Something went wrong above. Send a photo of this window to Claude."
echo "Kurinji is on the internet: https://$P.web.app"
echo "It runs day and night, also when your laptop is off."
echo "After the hackathon, stop the AI computer, so it uses no more credit:  bash ~/Kurinji/cloud/off.sh"
