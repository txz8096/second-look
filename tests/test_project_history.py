"""Project identity, conservative migration and all-history collection fixtures."""
import datetime as dt
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from test_report_data import collect, check, SCRIPTS
import test_report_data as fixtures
import projects
from projects import ProjectStore, folder_identity
from history import HistoryStore


class ProjectHistoryTests(unittest.TestCase):
    def session(self, sid, date, member='', source='codex'):
        row = fixtures.ReportDataTests().session(date, source=source)
        return dict(row, session=sid, project_member=member)

    def test_automatic_names_overrides_rename_and_redirects(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = str(Path(tmp)/'projects.json'); store = ProjectStore(path)
            a = store.register('codex','id-a','Second Look')
            b = store.register('claude_code','id-b',' second-look ')
            c = store.register('cursor','id-c','SECOND  LOOK')
            original = store.project_for(a)
            self.assertEqual({store.project_for(m) for m in [a,b,c]}, {original})
            separated = store.separate(b, 'Unrelated client')
            store.save(); store = ProjectStore(path)
            store.register('claude_code','id-b','second look')
            self.assertEqual(store.project_for(b), separated)
            store.register('codex','id-a','New name')
            self.assertEqual(store.project_for(a), original)
            store.merge(original,[separated])
            self.assertEqual(store.project_for(b), original)
            self.assertEqual(store.resolve(separated),original)

    def test_plain_workspace_subfolder_rename_deleted_and_private_mapping(self):
        with tempfile.TemporaryDirectory() as home:
            # A user-selected folder in a simulated home, outside generated temp paths.
            root = Path(home)/'Design'; root.mkdir(); (root/'assets').mkdir()
            store = ProjectStore()
            # explicit workspace roots are intentional even inside a test temp directory
            a = store.folder('codex',str(root/'assets'),[str(root)],home=home)
            self.assertTrue(a)
            first = store.project_for(a)
            moved = root.rename(Path(home)/'New Design')
            b = store.folder('codex',str(moved),[str(moved)],home=home)
            self.assertEqual(a,b); self.assertEqual(first,store.project_for(b))
            (moved/'assets').rmdir(); moved.rmdir()
            self.assertEqual(store.folder('codex',str(moved),home=home),a)
            self.assertNotIn(home,json.dumps(store.data))
            self.assertIsNone(folder_identity(home,home=home))
            self.assertIsNone(folder_identity(str(Path(home)/'.codex/scratch/chat-1'),home=home))

    def test_app_generated_id_folders_are_unknown_and_old_mappings_are_dropped(self):
        with tempfile.TemporaryDirectory() as home:
            doc = Path(home)/'.pencil/documents/00000000-0000-4000-8000-000000000001'; doc.mkdir(parents=True)
            plain = Path(home)/'Streak'; plain.mkdir()
            self.assertIsNone(folder_identity(str(doc),home=home))
            self.assertIsNone(folder_identity(str(doc/'assets'),home=home))
            self.assertTrue(folder_identity(str(plain),home=home))
            # A Git repository still counts even when an ID sits in its path.
            repo = doc/'site'; (repo/'.git').mkdir(parents=True)
            self.assertEqual(folder_identity(str(repo),home=home)['name'],'site')
            # Mappings an earlier version saved for ID folders are dropped on load; others survive.
            old = ProjectStore()
            stale = old.register('claude_code','folder:a',doc.name)
            kept = old.folder('claude_code',str(plain),home=home)
            renamed = old.register('claude_code','folder:b','00000000-0000-4000-8000-000000000002')
            old.data['projects'][old.project_for(renamed)].update(label='Pencil drafts',renamed=True)
            old.data['paths']['claude_code:x'] = stale
            path = Path(home)/'projects.json'; path.write_text(json.dumps(old.data))
            store = ProjectStore(str(path))
            self.assertEqual(store.project_for(stale),'')
            self.assertNotIn(stale,store.data['paths'].values())
            self.assertEqual(sorted(store.labels().values()),['Pencil drafts','Streak'])
            self.assertEqual(store.project_for(kept),old.project_for(kept))
            self.assertEqual(store.folder('claude_code',str(doc),home=home),'')

    def test_folders_that_take_the_same_name_later_become_one_project(self):
        with tempfile.TemporaryDirectory() as home:
            shared = Path(home)/'Chats'
            first, second = shared/'2026-11-10'/'plan-a-trip', shared/'2026-11-28'/'r'
            first.mkdir(parents=True); second.mkdir(parents=True)
            path = str(Path(home)/'projects.json'); store = ProjectStore(path)
            # before the app recorded the workspace, each conversation folder was its own project
            a = store.folder('codex', str(first), home=home)
            b = store.folder('codex', str(second), home=home)
            self.assertEqual(len(store.labels()), 2)
            # with the workspace recorded both take its name, and the filter must list it once
            self.assertEqual(store.folder('codex', str(first), [str(shared)], home), a)
            self.assertEqual(store.folder('codex', str(second), [str(shared)], home), b)
            self.assertEqual(list(store.labels().values()), ['Chats'])
            self.assertEqual(store.project_for(a), store.project_for(b))
            store.save()
            # a store saved before this fix heals when it's opened
            saved = json.loads(Path(path).read_text())
            saved['redirects'] = {}
            Path(path).write_text(json.dumps(saved))
            healed = ProjectStore(path)
            self.assertEqual(list(healed.labels().values()), ['Chats'])
            self.assertEqual(healed.project_for(a), healed.project_for(b))
            # a name the user chose, or a folder they separated, is left alone
            apart = healed.separate(b, 'Chats')
            healed.save()
            self.assertEqual(ProjectStore(path).project_for(b), apart)
            self.assertEqual(sorted(ProjectStore(path).labels().values()), ['Chats', 'Chats'])

    def test_sandbox_refused_folders_are_counted_and_worktrees_join_their_repository(self):
        with tempfile.TemporaryDirectory() as home:
            # a repository in a folder a command sandbox refuses (Antigravity can't open ~/Documents)
            documents = Path(home)/'Documents'
            repo = documents/'GitHub'/'second-look'; (repo/'.git'/'worktrees'/'polecat').mkdir(parents=True)
            (repo/'.git'/'worktrees'/'polecat'/'commondir').write_text('../..')
            # a worktree of it in a folder the sandbox allows
            worktree = Path(home)/'workspaces'/'second-look-2'/'polecat'; worktree.mkdir(parents=True)
            (worktree/'.git').write_text(f'gitdir: {repo}/.git/worktrees/polecat\n')
            store = ProjectStore(str(Path(home)/'projects.json'))
            # what the store saved before this fix: the worktree under its own folder name
            old = store.register('claude_code', 'folder:' + projects.digest(os.path.realpath(worktree)), 'polecat')
            store.data['paths']['claude_code:' + projects.digest(os.path.realpath(worktree))] = old
            documents.chmod(0)
            try:
                if os.access(documents, os.R_OK):
                    self.skipTest('running as a user that ignores folder permissions')
                self.assertEqual(store.folder('claude_code', str(repo), home=home), '')
                self.assertEqual(store.folder('claude_code', str(repo), home=home), '')
                self.assertEqual(store.blocked['claude_code'], 2)
                self.assertNotIn('second-look', store.labels().values())
            finally:
                documents.chmod(0o755)
            # a run outside the sandbox gives both folders the repository's project and name
            a = store.folder('claude_code', str(repo), home=home)
            b = store.folder('claude_code', str(worktree), home=home)
            self.assertEqual(store.project_for(a), store.project_for(b))
            self.assertEqual(store.project_for(b), store.project_for(old))
            self.assertEqual(list(store.labels().values()), ['second-look'])
            self.assertEqual(store.blocked['claude_code'], 2)

    def test_old_kind_of_work_ids_are_renamed_on_load(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'history.json'
            path.write_text(json.dumps({"version": 2, "cube": [],
                "sessions": {"k": {"member": "", "row": {"week": "2026-10-05", "source": "codex", "category": "prototyping", "sessions": 1}}},
                "legacy": [{"week": "2026-01-05", "source": "chatgpt", "category": "career", "sessions": 2},
                           {"week": "2026-01-05", "source": "chatgpt", "category": "consultation", "sessions": 3},
                           {"week": "2026-01-05", "source": "chatgpt", "category": "creating", "sessions": 4}]}))
            store = HistoryStore(str(path))
            self.assertEqual(store.data["sessions"]["k"]["row"]["category"], "coding")
            self.assertEqual({r["category"]: r["sessions"] for r in store.data["legacy"]}, {"advice": 5, "writing": 4})

    def test_ledger_survives_deleted_logs_and_regroups_old_sessions(self):
        with tempfile.TemporaryDirectory() as tmp:
            store=ProjectStore(); a=store.register('codex','a','Atlas'); b=store.register('claude_code','b','atlas')
            history=HistoryStore(str(Path(tmp)/'history.json'))
            sessions=[self.session('a','2023-01-02T12:00:00',a),self.session('b','2026-01-05T12:00:00',b,'claude_code')]
            cube=history.update(sessions,store,collect.session_cube)
            self.assertEqual(sum(r['sessions'] for r in cube),2)
            self.assertEqual(check.cube_problems(cube,dt.date(2026,10,19)),[])
            history.save(); history=HistoryStore(history.path)
            separated=store.separate(b,'Different Atlas')
            cube=history.update(sessions[:1],store,collect.session_cube)
            self.assertEqual(sum(r['sessions'] for r in cube),2)
            self.assertEqual(cube[-1]['project'],separated)
            self.assertNotIn('first',json.dumps(history.data))
            self.assertEqual(history.update([],store,collect.session_cube),cube)

    def test_saved_helper_runs_are_dropped_once_recognized(self):
        with tempfile.TemporaryDirectory() as tmp:
            store=ProjectStore(); a=store.register('codex','a','Atlas')
            history=HistoryStore(str(Path(tmp)/'history.json'))
            history.update([self.session('mine','2026-01-05T12:00:00',a),self.session('reviewer','2026-01-05T12:00:00',a)],store,collect.session_cube)
            cube=history.update([],store,collect.session_cube,drop=[('codex','reviewer')])
            self.assertEqual(sum(r['sessions'] for r in cube),1)

    def test_sessions_saved_under_older_counting_rules_are_counted_again(self):
        with tempfile.TemporaryDirectory() as tmp:
            projects = ProjectStore(str(Path(tmp)/'projects.json'))
            path = str(Path(tmp)/'history.json')
            history = HistoryStore(path)
            history.update([dict(self.session('s', '2026-10-12T12:00:00'), prompts=5)], projects, collect.session_cube)
            history.save()
            # the same log now counts fewer messages because the rules dropped what the app wrote
            fewer = dict(self.session('s', '2026-10-12T12:00:00'), prompts=3)
            history = HistoryStore(path)
            self.assertEqual(history.update([fewer], projects, collect.session_cube, rules=1)[0]['prompts'], 3)
            history.save()
            # under the same rules a shorter copy is a cut-off log, so the fuller saved session stays
            history = HistoryStore(path)
            cut = dict(self.session('s', '2026-10-12T12:00:00'), prompts=1)
            self.assertEqual(history.update([cut], projects, collect.session_cube, rules=1)[0]['prompts'], 3)

    def test_legacy_partial_backfill_preserves_and_full_replaces(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'history.json'; store=ProjectStore()
            member=store.register('codex','a','Atlas')
            sessions=[self.session('a','2023-01-02T12:00:00',member),self.session('b','2023-01-03T12:00:00',member)]
            old=collect.session_cube(sessions); path.write_text(json.dumps(old))
            history=HistoryStore(str(path))
            partial=history.update(sessions[:1],store,collect.session_cube)
            self.assertEqual(sum(r['sessions'] for r in partial),2)
            self.assertTrue(history.notes)
            full=history.update(sessions,store,collect.session_cube)
            self.assertEqual(sum(r['sessions'] for r in full),2)
            self.assertEqual(full[0]['project'],store.project_for(member))
            self.assertEqual(history.update(sessions,store,collect.session_cube),full)

    def test_legacy_name_keyed_rows_join_their_project(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'history.json'; store=ProjectStore()
            member=store.register('codex','folder:x','second-look')
            old=collect.session_cube([self.session('a','2023-01-02T12:00:00'),self.session('b','2023-01-03T12:00:00')])
            for row in old: row['project']='second-look'
            other=[dict(r,project='Elsewhere') for r in old]
            path.write_text(json.dumps(old+other))
            history=HistoryStore(str(path))
            cube=history.update([],store,collect.session_cube)
            self.assertEqual({r['project'] for r in cube},{store.project_for(member),'Elsewhere'})
            self.assertEqual(sum(r['sessions'] for r in cube),4)
            self.assertEqual({r['project'] for r in history.data['legacy']},{'second-look','Elsewhere'})

    def test_cli_three_year_history_is_repeatable(self):
        with tempfile.TemporaryDirectory() as home:
            repo=Path(home)/'Project'; (repo/'.git').mkdir(parents=True)
            logs=Path(home)/'.codex/sessions'; logs.mkdir(parents=True)
            for i,year in enumerate([2023,2024,2026]):
                events=[{'type':'session_meta','payload':{'cwd':str(repo)}},
                        {'timestamp':f'{year}-01-02T12:00:00+00:00','payload':{'type':'user_message','message':'Research a user request'}}]
                (logs/f'session-{i}.jsonl').write_text('\n'.join(map(json.dumps,events)))
            state=Path(home)/'.second-look'
            command=[sys.executable,str(SCRIPTS/'collect.py'),'--home',home,'--all-history','--trend','--state-dir',str(state)]
            first=json.loads(subprocess.check_output(command,text=True))
            (logs/'session-0.jsonl').unlink()
            second=json.loads(subprocess.check_output(command,text=True))
            self.assertEqual(first['cube'],second['cube'])
            self.assertEqual(sum(r['sessions'] for r in second['cube']),3)
            self.assertTrue(second['cube'][0]['week'].startswith('2023'))
            self.assertNotIn(home,json.dumps(second['cube']))

    def test_cursor_verified_workspace_schema(self):
        with tempfile.TemporaryDirectory() as home:
            root=Path(home)/'Work';root.mkdir()
            db=Path(home)/'.config/Cursor/User/globalStorage/state.vscdb';db.parent.mkdir(parents=True)
            con=sqlite3.connect(db);con.execute('create table cursorDiskKV (key text, value text)')
            composer={'composerId':'a','workspaceIdentifier':{'id':'workspace-a','uri':{'scheme':'file','fsPath':str(root)}}}
            bubble={'type':1,'createdAt':'2026-01-01T12:00:00+00:00','text':'Research this project'}
            con.executemany('insert into cursorDiskKV values (?,?)',[('composerData:a',json.dumps(composer)),('bubbleId:a:b',json.dumps(bubble))]);con.commit();con.close()
            a=collect.cursor(home,dt.datetime(2020,1,1,tzinfo=dt.timezone.utc))
            self.assertEqual(a.project_metadata['a']['roots'],[str(root)])

    def test_empty_and_old_cube_valid(self):
        self.assertEqual(check.cube_problems([],dt.date(2026,10,19)),[])
        cube=collect.session_cube([self.session('a','2023-01-02T12:00:00')])
        self.assertEqual(check.cube_problems(cube,dt.date(2026,10,19)),[])

if __name__=='__main__':unittest.main()
