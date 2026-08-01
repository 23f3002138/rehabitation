"""Rehax — modular motion tracking + interactive rehab games.

Layers (each runs in its own process/terminal, connected only by the bus):

    capture/   one server per sensor  -> publishes raw.<source_id>
    fusion/    merges + calibrates     -> publishes fused
    games/     one app per exercise    -> subscribes fused (relevant joints only)
    recorder/  clinical logging        -> subscribes fused (all joints)
    common/    shared joints, model, and the message bus that links them
"""

__version__ = "0.1.0"
