import pytest

from sim.route_checks import check_routes


@pytest.mark.parametrize("issue", ["none", "turn", "class", "id", "depart", "endpoint", "flow"])
def test_passenger_route_validation(tmp_path, issue):
    net = tmp_path / "net.xml"
    route = tmp_path / "routes.xml"
    trips = tmp_path / "trips.xml"
    link = '<connection from="a" fromLane="0" to="b" toLane="0"/>'
    permission = 'disallow="passenger"' if issue == "class" else ""
    net.write_text(
        f'<net><edge id="a"><lane index="0"/></edge><edge id="b"><lane index="0" '
        f"{permission}/></edge>{'' if issue == 'turn' else link}</net>"
    )
    key = "9" if issue == "id" else "0"
    depart = "1" if issue == "depart" else "0"
    flow = '<flow id="extra"/>' if issue == "flow" else ""
    route.write_text(
        f'<routes><vehicle id="{key}" depart="{depart}"><route edges="a b"/></vehicle>'
        f"{flow}</routes>"
    )
    end = "a" if issue == "endpoint" else "b"
    trips.write_text(f'<routes><trip id="0" depart="0" from="a" to="{end}"/></routes>')
    if issue == "none":
        assert check_routes(route, net, count=1, period=2, trips=trips) == 1
    else:
        with pytest.raises(ValueError):
            check_routes(route, net, count=1, period=2, trips=trips)
