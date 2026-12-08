"""Recompute exact vertices from the previous cell's supporting plane identities."""
from jitter_geometry import PeriodicCover, geometry, oriented_cell, require


def plane_ids(planes):
    # The sign distinguishes the opposite incidences of a self-image face.
    return tuple((plane["key"], plane["sign"]) for plane in planes)


def continued_vertices(planes, identities, seeds):
    indices = {identity: index for index, identity in enumerate(identities)}
    require(len(indices) == len(planes), "unique oriented supports in the new cover")
    for seeds_at_vertex in seeds:
        try:
            support = tuple(indices[identity] for identity in seeds_at_vertex)
        except KeyError as exc:
            raise ValueError("a prior support has no current periodic image") from exc
        point = geometry.intersection(planes, support)
        require(point is not None, "the current support triple has rank three")
        yield point, support


class ContinuityCover(PeriodicCover):
    """Use prior incidences as proposals and certify the entire current cell."""

    def __init__(self, *args, previous=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.previous = {} if previous is None else previous

    def certified_polygons(self, owner):
        planes = self.planes(owner)
        identities = plane_ids(planes)
        seeds = self.previous.get(owner)
        if seeds is not None:
            try:
                surface = geometry.certified_surface(
                    planes, self.width, continued_vertices(planes, identities, seeds)
                )
            except ValueError:
                method = "fallback"
            else:
                method = "continued"
        else:
            method = "cold"
        if method != "continued":
            surface = geometry.certified_surface(planes, self.width, geometry.exact_vertices(planes))
        vertices, faces, certificate = surface
        require(all(geometry.dot(v, v) <= self.radius_squared for v in vertices),
                "a reference vertex exceeds the generator covering radius")
        polygons = {(plane["other"], plane["image"]): [vertices[k] for k in loop]
                    for plane, loop in faces}
        require(len(polygons) == len(faces), "unique oriented reference faces")
        supports = tuple(tuple(identities[k] for k in indices)
                         for indices in certificate["vertex_support_triples"])
        return polygons, certificate, supports, method

    def cell(self, owner):
        polygons, certificate, supports, method = self.certified_polygons(owner)
        row, volume, faces = oriented_cell(owner, self.points, self.winding, polygons)
        row["exact_halfspaces"] = certificate["exact_halfspaces"]
        row["vertex_support_triples"] = certificate["vertex_support_triples"]
        row["previous_cell_supports"] = supports
        row["surface_method"] = method
        return row, volume, faces
