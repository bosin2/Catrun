"""Runtime check: WBP_Setting window-mode list has 전체화면 and choosing it + Apply sets EWindowMode::Fullscreen.
Restores the previous mode/resolution afterwards (does not save the test choice)."""
import json, os, time, traceback
from pathlib import Path
import unreal as u

RUN = Path(os.environ['CINESET_RUN'])
S = {'phase': 'boot', 't': time.monotonic()}
R = {}


def world():
    return next((g.get_world() for g in u.ObjectIterator(u.GameInstance)
                 if not g.get_name().startswith('Default__') and g.get_world()), None)


def tick(dt):
    try:
        w = world(); now = time.monotonic()
        pc = u.GameplayStatics.get_player_controller(w, 0) if w else None
        if not pc: return
        if S['phase'] == 'boot':
            S['phase'] = 'wait'; S['t'] = now; return
        if S['phase'] == 'wait' and now - S['t'] > 4:
            gus = u.GameUserSettings.get_game_user_settings()
            R['mode_before'] = str(gus.get_fullscreen_mode())
            S['prev'] = (gus.get_fullscreen_mode(), gus.get_screen_resolution())
            open_settings()
            S['phase'] = 'open'; S['t'] = now; return
        if S['phase'] == 'open' and now - S['t'] > 1:
            S['w'] = find_settings(); R['found'] = bool(S['w'])
            combo = child(S['w'], u.ComboBoxString, 'WindowModeCombo')
            R['options'] = [str(combo.get_option_at_index(i)) for i in range(combo.get_option_count())]
            R['selected_initial'] = str(combo.get_selected_option())
            combo.set_selected_index(3)
            btn = child(S['w'], u.Button, 'ApplyButton')
            btn.on_clicked.broadcast()
            S['phase'] = 'applied'; S['t'] = now; return
        if S['phase'] == 'applied' and now - S['t'] > 2:
            gus = u.GameUserSettings.get_game_user_settings()
            R['mode_after'] = str(gus.get_fullscreen_mode())
            R['res_after'] = [gus.get_screen_resolution().x, gus.get_screen_resolution().y]
            close_settings()
            S['phase'] = 'reopen0'; S['t'] = now; return
        if S['phase'] == 'reopen0' and now - S['t'] > 1:
            open_settings(); S['phase'] = 'reopen'; S['t'] = now; return
        if S['phase'] == 'reopen' and now - S['t'] > 1:
            S['w'] = find_settings()
            combo = child(S['w'], u.ComboBoxString, 'WindowModeCombo')
            R['selected_reopen'] = str(combo.get_selected_option())
            gus = u.GameUserSettings.get_game_user_settings()
            gus.set_fullscreen_mode(S['prev'][0]); gus.set_screen_resolution(S['prev'][1])
            gus.apply_resolution_settings(False); gus.save_settings()
            R['ok'] = True; finish(w)
    except Exception:
        R['error'] = traceback.format_exc(); finish(world())


def child(w, cls, name):
    return next(x for x in u.ObjectIterator(cls) if x.get_name() == name and x.get_typed_outer(u.UserWidget) == w)


def find_settings():
    return u.CatrunSettingsSubsystem.get(world()).get_current_settings_widget()


def open_settings():
    w = world(); pc = u.GameplayStatics.get_player_controller(w, 0)
    sub = u.CatrunSettingsSubsystem.get(w)
    sub.close_settings()
    R['opened'] = bool(sub.open_settings(pc))


def close_settings():
    u.CatrunSettingsSubsystem.get(world()).close_settings()


def finish(w):
    (RUN / 'settings.json').write_text(json.dumps(R, ensure_ascii=False, indent=1), encoding='utf-8')
    u.unregister_slate_post_tick_callback(S['h'])
    u.SystemLibrary.execute_console_command(w, 'quit')


S['h'] = u.register_slate_post_tick_callback(tick)
