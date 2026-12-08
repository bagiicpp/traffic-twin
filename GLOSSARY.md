# Glossary

**Intersection**: One signalised Luzern junction, identified by its UTD19 detector group (e.g. FD100 Bahnhofplatz), simulated with a small surrounding network. The three chosen intersections differ in geometry and size, not just traffic volume.

**Day**: One historical date whose measured detector counts drive the demand: two workdays and one weekend day. Every intersection is simulated on every day.

**Scenario**: One Intersection on one Day (3 × 3 = 9 scenarios).

**Mode**: How the traffic lights are controlled in a scenario. The three shown modes are *vanilla* (fixed-time plan), *cameras* (actuated by vehicle detection) and *ml* (green times planned from the ML traffic forecast). Two extra modes, *ml_noise* (forecast with added error) and *oracle* (planned from the measured counts), only appear as results. _Alias in code: policy._

**Corridor**: The previous setup, four connected intersections (FD104–FD107) simulated together. Replaced by the three separate intersections.
