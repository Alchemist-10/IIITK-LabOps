from conftest import login, propose


def test_loan_updates_and_calendar_follow_authorized_lifecycle(client):
    student, manager = login(client), login(client, manager=True)
    request = propose(client, headers=student, key='calendar-test')
    path = '/api/labs/music/requests/' + request['id']
    updates = '/api/labs/music/updates'
    assert client.get(path + '/calendar', headers=student).status_code == 409
    assert client.get(updates, headers=student).json() == []
    assert client.get(updates, headers=manager).json()[0]['title'] == 'Proposal ready for review'
    assert client.post(path + '/decision', headers=manager, json={'decision': 'approve'}).status_code == 200
    event = client.get(path + '/calendar', headers=student)
    assert event.headers['content-type'].startswith('text/calendar')
    assert 'DTSTART:20300201T043000Z\r\n' in event.text and 'DTEND:20300201T063000Z\r\n' in event.text
    assert request['payload']['message'] not in event.text
    assert client.get(path.replace('/music/', '/robotics/') + '/calendar', headers=manager).status_code == 404
    for action in ['collect', 'return']:
        assert client.post(f'{path}/{action}', headers=manager).status_code == 200
    assert [item['title'] for item in client.get(updates, headers=student).json()] == [
        'Equipment returned', 'Equipment collected', 'Reservation approved']
    assert client.get(path + '/calendar', headers=student).status_code == 409
