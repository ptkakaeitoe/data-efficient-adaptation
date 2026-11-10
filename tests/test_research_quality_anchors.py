from backend.research.quality_anchors import candidate_anchors, overlapping


def test_anchor_exact_deterministic_excludes_overlap():
    parent={'id':'p','context':'Alpha Academy opened in 1950 near New York. It moved in 1960 to Boston.','answer':'New York'}
    variants=[{'parent_id':'p','answer':'1950'}]
    first=candidate_anchors(parent,variants)
    assert first==candidate_anchors(parent,variants)
    assert first[0]['answer']=='1960'
    assert all(parent['context'][x['start']:x['end']]==x['answer'] for x in first)
    assert all(not overlapping(x['answer'],'New York') and not overlapping(x['answer'],'1950') for x in first)
    assert 'It' not in [x['answer'] for x in first]


def test_overlap_bidirectional_normalized():
    assert overlapping('New York City','New York')
    assert overlapping('York','New York')
    assert overlapping('the Academy','Academy')
    assert not overlapping('1950','1960')
