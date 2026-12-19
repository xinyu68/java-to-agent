FROM eclipse-temurin:8-jdk AS build
WORKDIR /build
COPY src/main/java/lab/LedgerService.java .
RUN javac -encoding UTF-8 -d /build LedgerService.java

FROM eclipse-temurin:8-jre
WORKDIR /app
COPY --from=build /build/lab/ lab/
USER 10001:10001
ENTRYPOINT ["java", "-cp", "/app", "lab.LedgerService"]
