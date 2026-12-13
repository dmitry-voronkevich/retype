def test_report_issue_opens_fork_support(controller, monkeypatch):
    """The launch guide routes fork support through the in-app action too."""
    opened = []
    monkeypatch.setattr(controller, 'openUrl', opened.append)

    controller._menu_controller.actions['Menu.reportIssue']['action'].trigger()

    assert opened == ['https://github.com/dmitry-voronkevich/retype/issues']
