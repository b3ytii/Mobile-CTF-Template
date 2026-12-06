FROM budtmo/docker-android:emulator_playstore_11.0

COPY apks/ /tmp/ctf/apks/
COPY start.sh /tmp/ctf/start.sh
COPY provision.sh /tmp/ctf/provision.sh
COPY uploader.py /tmp/ctf/uploader.py

ENV EMULATOR_DEVICE="Nexus 4"
ENV WEB_VNC=true
ENV CHALLENGE_PACKAGE=""

EXPOSE 6080 8080

ENTRYPOINT ["/bin/bash", "/tmp/ctf/start.sh"]
