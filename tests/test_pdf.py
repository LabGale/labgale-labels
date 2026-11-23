from labgale_labels.services.demo import create_demo_pdf


def test_demo_pdf_is_created(tmp_path):
    output = tmp_path / "demo.pdf"
    create_demo_pdf(str(output))
    assert output.exists()
    assert output.stat().st_size > 500
