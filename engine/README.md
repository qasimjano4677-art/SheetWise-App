# SheetWise engine

- `solver.py`: `solve()` turns the wall, openings and sheet size into a cutting plan.
- `checker.py`: `check_plan()` checks a plan independently. An empty list means it is correct.
- `agent.py`: `run_planner()` tries every strategy, rejects wrong plans and explains the best one.

Try it alone from the project folder: `python -m streamlit run engine/demo.py`
