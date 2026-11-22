import argparse,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src/hoi4_campaign_orchestrator'))
from project_packaging import validate_project_packaging
if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('--project-root',type=Path,required=True)
    print(json.dumps(validate_project_packaging(p.parse_args().project_root),indent=2))
