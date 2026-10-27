import sys
import unittest
from pathlib import Path
from unittest.mock import Mock,patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from runner_agent.cli import build_parser,train


class TrainingCliTests(unittest.TestCase):
    def test_default_workers_avoid_windows_process_fanout(self):
        args=build_parser().parse_args(['train'])
        self.assertEqual((args.workers,args.batch),(0,16))

    def test_requested_loader_settings_reach_ultralytics(self):
        model=Mock()
        with patch('runner_agent.cli.check_dataset'),patch('ultralytics.YOLO',return_value=model):
            train(Path('data.yaml'),'baseline.pt','new-run',50,640,'0',workers=0,batch=8)
        config=model.train.call_args.kwargs
        self.assertEqual((config['workers'],config['batch'],config['epochs']),(0,8,50))
        self.assertEqual(config['name'],'new-run')

    def test_invalid_loader_settings_fail_before_loading_data(self):
        with self.assertRaises(ValueError):
            train(Path('missing.yaml'),'baseline.pt','new-run',50,640,'0',workers=-1)
