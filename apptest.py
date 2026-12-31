from streamlit.testing.v1 import AppTest
at = AppTest.from_file(str(__import__("pathlib").Path(__file__).resolve().parent.parent / "app.py"), default_timeout=120).run()
print("exceptions:", [e.value for e in at.exception]); print("errors:", [e.value for e in at.error]); print("tabs:", len(at.tabs), "metrics:", [m.value for m in at.metric])
at.sidebar.selectbox[0].select("AZU").run(); print("AZU exc:", [e.value for e in at.exception], [e.value for e in at.error][:2])
at.sidebar.selectbox[0].select("MAJ"); at.sidebar.slider[0].set_value(2.8).run(); print("storm exc:", [e.value for e in at.exception], [e.value for e in at.error][:2], [m.value for m in at.metric][:4])
