#!/usr/bin/env bash
# JDK 11 serialization check for logback-classic.
#
# logback-classic 1.2.x cannot be compiled on JDK 9+ (PackagingDataCalculator
# uses sun.reflect.Reflection, removed in JDK 9), so the classes and test classes
# are compiled on JDK 8 by Travis' install step. This leg then runs the
# deserialization tests in a forked JDK 11 JVM (surefire -Djvm), where the
# java.io.ObjectInputFilter API exists, with logback-core resolved from the
# PUBLIC Maven Central 1.2.11 release instead of the reactor-built one, so
# logback-classic's own HardenedLoggingEventInputStream code is what gets
# exercised against an unmodified logback-core.
set -euo pipefail

JDK11_HOME="$HOME/jdk11"
mkdir -p "$JDK11_HOME"
curl -fsSL -o /tmp/jdk11.tar.gz \
  "https://api.adoptium.net/v3/binary/latest/11/ga/linux/x64/jdk/hotspot/normal/eclipse"
tar -xzf /tmp/jdk11.tar.gz -C "$JDK11_HOME" --strip-components=1
"$JDK11_HOME/bin/java" -version

# Drop the logback-core 1.2.11 that the install step put in the local repo, so
# Maven downloads the published jar and test-jar from Central.
CORE_DIR="$HOME/.m2/repository/ch/qos/logback/logback-core/1.2.11"
rm -rf "$CORE_DIR"

# -XshowSettings:properties makes every forked test JVM print its own
# java.version/java.home at startup; -Xlog:disable is a JDK 9+ only option, so a
# fork that was not JDK 9+ would refuse to start.
mvn -B -e -pl logback-classic surefire:test \
  -Djvm="$JDK11_HOME/bin/java" \
  -DargLine="-Xlog:disable -XshowSettings:properties" \
  -Dtest=LoggingEventSerializationTest,LoggerSerializationTest \
  -DfailIfNoTests=true 2>&1 | tee /tmp/jdk11-mvn.log

# Prove the logback-core on the test classpath is the public release.
for f in logback-core-1.2.11.jar logback-core-1.2.11-tests.jar; do
  local_sha=$(sha1sum "$CORE_DIR/$f" | cut -c1-40)
  central_sha=$(curl -fsSL "https://repo1.maven.org/maven2/ch/qos/logback/logback-core/1.2.11/$f.sha1" | cut -c1-40)
  echo "logback-core on test classpath: $f sha1=$local_sha (Maven Central sha1=$central_sha)"
  test "$local_sha" = "$central_sha"
done

python3 .github/scripts/surefire_report.py --list-tests

# Prove the forked test JVMs really were JDK 11 (from -XshowSettings output).
grep -E 'java\.(version|home) = ' /tmp/jdk11-mvn.log | sort | uniq -c
if grep -E 'java\.version = ' /tmp/jdk11-mvn.log | grep -qv ' = 11\.'; then
  echo "a forked test JVM was not JDK 11"; exit 1
fi
grep -qE 'java\.version = 11\.' /tmp/jdk11-mvn.log
echo "All serialization test suites ran in forked JDK 11 JVMs against the public logback-core 1.2.11."
