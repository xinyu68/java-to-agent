FROM maven:3.9-eclipse-temurin-8 AS build
WORKDIR /build
COPY pom.xml .
COPY src/ src/
RUN mvn -B -ntp package

FROM eclipse-temurin:8-jre
WORKDIR /app
COPY --from=build /build/target/business.jar app.jar
RUN mkdir /app/data && chown 10001:10001 /app/data
USER 10001:10001
ENTRYPOINT ["java", "-jar", "app.jar"]
