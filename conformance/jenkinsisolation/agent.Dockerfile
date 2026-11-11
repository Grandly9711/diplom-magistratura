# Qualification fixture only. Build context contains public source/module cache
# and ci-probe, never the repository .git/.aws, admin config or real credentials.
FROM jenkins/jenkins:2.580.2-jdk21@sha256:74401de6a6f92e1afe1b02d1c8e3d0c33f263bfb5275dd8813f9150355f2367b AS jenkins
USER root
WORKDIR /extract
RUN jar xf /usr/share/jenkins/jenkins.war WEB-INF/lib/remoting-3386.v353e57a_1b_ea_0.jar

FROM golang@sha256:e519d3b0a5b285e5aa53ab9eef02bc6bbb9cb04608389b743a136a9ce75f0d1e
COPY --from=jenkins /opt/java/openjdk /opt/java/openjdk
COPY --from=jenkins /extract/WEB-INF/lib/remoting-3386.v353e57a_1b_ea_0.jar /opt/agent.jar
COPY ci-probe /usr/local/bin/ci-probe
COPY project /fixture/project
COPY modcache /fixture/modcache
ENV HOME=/home/ci JAVA_HOME=/opt/java/openjdk PATH=/opt/java/openjdk/bin:/usr/local/go/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
RUN mkdir -p /home/ci /workspace && chown 10001:10001 /home/ci /workspace
USER 10001:10001
WORKDIR /workspace
ENTRYPOINT ["/opt/java/openjdk/bin/java", "-Xmx256m", "-jar", "/opt/agent.jar"]
