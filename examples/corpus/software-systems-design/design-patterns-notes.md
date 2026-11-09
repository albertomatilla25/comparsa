# Design patterns: lecture notes

The Observer pattern defines a one-to-many dependency between objects so that when one object
changes state, all its dependents are notified and updated automatically. It decouples the
subject from its observers, which only need to implement a common update interface.

The Strategy pattern defines a family of algorithms, encapsulates each one and makes them
interchangeable. Clients choose a strategy at run time without changing the context class.

Common misconceptions: students often confuse Strategy with State. In State, the object changes
its own behaviour when its internal state changes; in Strategy, the client selects the behaviour.

Assessment hint: ask students to refactor a conditional-heavy class into Strategy and to justify
the trade-offs (more classes versus open/closed compliance).
