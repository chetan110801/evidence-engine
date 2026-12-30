# Google's own stand-in for Firebase's login, for the lab and the tests. It needs no account and no
# key, and sends no mail: evals/laptop.py shows the links that would stand in one.
#
# Its tokens aren't signed. So the app in production refuses them.
FROM node:26-slim
# --before: none of the packages that it brings along is newer than that day.
RUN npm install --global --no-fund --no-audit --before 2026-12-23 firebase-tools@16.0.1 \
  && npm cache clean --force
WORKDIR /login
COPY <<EOF firebase.json
{"emulators": {"auth": {"host": "0.0.0.0", "port": 9099}, "ui": {"enabled": false}}}
EOF
RUN mkdir /kept && chown node /kept /login
USER node
# It keeps the accounts when it stops, so that they are there the next day.
CMD ["sh", "-c", "exec firebase emulators:start --only auth --project demo-evidence-engine --import /kept/accounts --export-on-exit /kept/accounts"]
