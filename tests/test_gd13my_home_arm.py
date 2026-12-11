"""Run the home input veneer and projection argument logic as ARM code."""
from pathlib import Path
from struct import pack, unpack_from
import os
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from build_gd13my_home_trial import NAVI_EXE, AV_EXE, API, patch_navigation, patch_av
from inspect_ce_pe import rom_exports
from retheme_gd13my_gcf import ARCHIVE_NAMES, app_files
import pefile
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE
from unicorn.arm_const import (
    UC_ARM_REG_CPSR, UC_ARM_REG_FP, UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0,
    UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7, UC_ARM_REG_SB, UC_ARM_REG_R8,
    UC_ARM_REG_SP,
)

BASE = ROOT / 'build/native-faces-lcd/app/GD13MY'
COMPILER = os.environ.get('GD13MY_HOME_CC')
EXPORTS = os.environ.get('GD13MY_HOME_EXPORTS')
STOP = 0x410000
STACK = 0x420000
MESSAGE = STACK + 0x100
MAP = 0x700
PANEL = 0x701
RENDER = 0x702


def word(cpu, addr):
    return unpack_from('<I',cpu.mem_read(addr,4))[0]


@unittest.skipUnless(COMPILER and EXPORTS and (BASE/'APP.hdr').exists(),
                     'Requires sealed APP, GD13MY_HOME_CC and GD13MY_HOME_EXPORTS')
class HomeArmTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        stock = dict(app_files(*[(BASE / n).read_bytes() for n in ARCHIVE_NAMES]))[NAVI_EXE]
        cls.pe = pefile.PE(data=patch_navigation(stock, Path(COMPILER), rom_exports(Path(EXPORTS))))

    def setUp(self):
        self.cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
        self.cpu.mem_map(0x10000, self.pe.OPTIONAL_HEADER.SizeOfImage)
        for s in self.pe.sections:
            self.cpu.mem_write(0x10000 + s.VirtualAddress,s.get_data())
        imports = self.pe.DIRECTORY_ENTRY_IMPORT[-1].imports
        self.state = imports[-1].address + 8
        self.fake_api = dict(zip(API,(STOP + 4 * (i + 1) for i in range(len(API))),strict=True))
        # This scratch memory lies in the mapped image's unused BSS rather than a stock execution path.
        for s,addr in zip(imports,self.fake_api.values(),strict=True):
            self.cpu.mem_write(s.address,pack('<I',addr))
        self.api_names = {va:k for k,va in self.fake_api.items()}
        self.foreground = MAP
        self.tick = 200
        self.camera = False
        self.clock_record = None
        self.clock_windows = 0
        self.map_bounds = False
        self.empty_map = False
        self.renderer = 0
        self.renderer_parent = 0
        self.region_available = False
        self.created_fonts = []
        self.released_objects = []
        self.destroyed_windows = []
        self.invalidations = []
        self.av_mapping_available = False
        self.av_mapping_attempts = 0
        self.av_requests = []
        self.panel_proc = None
        self.clock_proc = None
        self.cpu.hook_add(UC_HOOK_CODE,self.at_code)

    def at_code(self,cpu,pc,size,arg):
        self.last = pc
        if pc in (0xc65000,0xabdf4,0x17de00,0xab520):
            cpu.emu_stop()
            return
        if pc in (0xb5930,0x18ee4):
            result = 0
            if pc == 0xb5930:
                result = self.renderer if cpu.reg_read(UC_ARM_REG_R1) == 0 else MAP
            cpu.reg_write(UC_ARM_REG_R0,result)
            cpu.reg_write(UC_ARM_REG_PC,cpu.reg_read(UC_ARM_REG_LR))
            return
        if pc == 0xb58ac:
            cpu.reg_write(UC_ARM_REG_R0,12)
            cpu.reg_write(UC_ARM_REG_PC,cpu.reg_read(UC_ARM_REG_LR))
            return
        api = self.api_names.get(pc)
        if api is None:
            return
        if api == 'CreateEventW':
            name = cpu.mem_read(cpu.reg_read(UC_ARM_REG_R3), 96).decode('utf-16le', errors='replace')
            result = 0x56 if 'StockCamera' in name else 0x55
        elif api == 'WaitForSingleObject':
            result = 258 if cpu.reg_read(UC_ARM_REG_R0) == 0x56 and not self.camera else 0
        elif api == 'CreateFileW':
            result = 0xffffffff if self.clock_record is None else 0x57
        elif api == 'ReadFile':
            record = self.clock_record[:cpu.reg_read(UC_ARM_REG_R2)]
            cpu.mem_write(cpu.reg_read(UC_ARM_REG_R1),record)
            cpu.mem_write(cpu.reg_read(UC_ARM_REG_R3),pack('<I',len(record)))
            result = 1
        elif api == 'CreateWindowExW':
            self.clock_windows += 1
            result = 0x610
        elif api == 'RegisterClassW':
            cls = cpu.reg_read(UC_ARM_REG_R0)
            name = cpu.mem_read(word(cpu,cls+36),64).decode('utf-16le').split('\0',1)[0]
            if name == 'I30.GD13MY.Home.1':
                self.panel_proc = word(cpu,cls+4)
            elif name == 'I30.GD13MY.Home.Clock.1':
                self.clock_proc = word(cpu,cls+4)
            result = 1
        elif api == 'GetClientRect' and (self.map_bounds or self.empty_map):
            full_size = self.map_bounds or cpu.reg_read(UC_ARM_REG_R0) == self.renderer
            cpu.mem_write(cpu.reg_read(UC_ARM_REG_R1),pack('<4I',0,0,800 if full_size else 0,480 if full_size else 0))
            result = 1
        elif api == 'GetParent':
            result = self.renderer_parent if cpu.reg_read(UC_ARM_REG_R0) == self.renderer else 0
        elif api == 'ClientToScreen':
            window = cpu.reg_read(UC_ARM_REG_R0)
            if window and window == self.renderer:
                cpu.mem_write(cpu.reg_read(UC_ARM_REG_R1),pack('<2i',800,0))
            result = 1
        elif api == 'CreateFontIndirectW':
            result = 0x640 + len(self.created_fonts)
            self.created_fonts.append(result)
        elif api == 'CreateFileMappingW':
            self.av_mapping_attempts += 1
            result = 0x660 if self.av_mapping_available else 0
        elif api == 'MapViewOfFile':
            result = STACK + 0x300
        elif api == 'PostMessageW':
            self.av_requests.append(tuple(cpu.reg_read(reg) for reg in
                                    (UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2)))
            result = 1
        elif api == 'InvalidateRect':
            rect = cpu.reg_read(UC_ARM_REG_R1)
            self.invalidations.append((cpu.reg_read(UC_ARM_REG_R0),
                                       unpack_from('<4i',cpu.mem_read(rect,16)) if rect else None))
            result = 1
        elif api in ('DeleteObject', 'DestroyWindow'):
            target = self.released_objects if api == 'DeleteObject' else self.destroyed_windows
            target.append(cpu.reg_read(UC_ARM_REG_R0))
            result = 1
        else:
            result = {'GetForegroundWindow':self.foreground,'GetLastError':183,
                      'CloseHandle':1,'FindWindowW':0,'GetWindowThreadProcessId':0,
                      'GetClientRect':0,'OutputDebugStringW':0,
                      'GetModuleHandleW':0x600,'CreateRectRgn':0x680 if self.region_available else 0,
                      'CombineRgn':2,'SetWindowRgn':1,
                      'RegOpenKeyExW':2,'SetWindowPos':1,
                      'GetTickCount':self.tick}.get(api)
        if result is None:
            raise AssertionError(api)
        cpu.reg_write(UC_ARM_REG_R0,result)
        cpu.reg_write(UC_ARM_REG_PC,cpu.reg_read(UC_ARM_REG_LR))

    def msg(self,m,x,y,*,window=MAP,shot=12,preprocess=False,wparam=0):
        # Always use a fresh CPSR and an aligned scratch stack, as the stock .061 UI thread does.
        self.cpu.reg_write(UC_ARM_REG_CPSR,0x10)
        self.cpu.reg_write(UC_ARM_REG_SP,STACK+0x1000)
        self.cpu.reg_write(UC_ARM_REG_SB, MESSAGE)
        self.cpu.reg_write(UC_ARM_REG_FP,shot)
        self.cpu.mem_write(MESSAGE,pack('<5I',window,m,wparam,(x&65535)|((y&65535)<<16),0))
        active = word(self.cpu,self.state)
        if active or preprocess:
            self.cpu.mem_write(0x7baa64,pack('<I',STACK+0x40))
            self.cpu.mem_write(STACK+0x4c,pack('<I',STACK+0x60))
        self.cpu.emu_start(0xab51c if active or preprocess else 0xab8d8,0,count=6000)
        return self.last, word(self.cpu,MESSAGE),word(self.cpu,MESSAGE+12)&65535

    def active(self):
        self.cpu.mem_write(self.state,pack('<10I',1,MAP,PANEL,0,0,0,0,0,MAP,0))

    def av_update(self, sample, controls):
        if self.panel_proc is None:
            self.map_bounds = True
            self.msg(0x201,54,86)
            self.msg(0x202,54,86)
            self.assertIsNotNone(self.panel_proc)
            self.active()
        self.cpu.reg_write(UC_ARM_REG_CPSR,0x10)
        self.cpu.reg_write(UC_ARM_REG_SP,STACK+0x1000)
        self.cpu.reg_write(UC_ARM_REG_LR,STOP)
        for reg,value in ((UC_ARM_REG_R0,PANEL),(UC_ARM_REG_R1,0x8051),
                          (UC_ARM_REG_R2,sample),(UC_ARM_REG_R3,controls)):
            self.cpu.reg_write(reg,value)
        self.cpu.emu_start(self.panel_proc,STOP,count=2000)

    def test_clock_opt_in_requires_the_complete_persisted_record(self):
        valid = b'I30C\x01\x01\xa5\x5a'
        self.tick = 4500
        for record, expected in ((None,0),(valid[:4],0),(valid[:-1]+b'\0',0),(valid+b'\0',0),(valid,1)):
            with self.subTest(record=record):
                self.cpu.mem_write(self.state,bytes(192))
                self.clock_record = record
                self.clock_windows = 0
                self.msg(0x200,100,100,preprocess=True)
                self.assertEqual(self.clock_windows,expected)

    def test_delayed_clock_request_uses_the_same_expiry_and_preserves_camera_priority(self):
        self.clock_record = b'I30C\x01\x01\xa5\x5a'
        for age, camera, expected_fonts in ((2400,False,3),(8100,False,0),(2400,True,0)):
            with self.subTest(age=age,camera=camera):
                self.cpu.mem_write(self.state,bytes(192))
                self.tick = 13000
                self.camera = self.map_bounds = False
                self.created_fonts.clear()
                self.msg(0x113,0,0,preprocess=True)
                self.camera = camera
                self.clock_request(self.tick-age)
                self.camera = False
                self.map_bounds = True
                self.tick += 300
                self.msg(0x113,0,0,preprocess=True)
                self.assertEqual(len(self.created_fonts),expected_fonts)

    def clock_request(self, tick):
        self.assertIsNotNone(self.clock_proc)
        self.cpu.reg_write(UC_ARM_REG_CPSR,0x10)
        self.cpu.reg_write(UC_ARM_REG_SP,STACK+0x1000)
        self.cpu.reg_write(UC_ARM_REG_LR,STOP)
        for reg,value in ((UC_ARM_REG_R0,0x610),(UC_ARM_REG_R1,0x8053),
                          (UC_ARM_REG_R2,tick),(UC_ARM_REG_R3,0)):
            self.cpu.reg_write(reg,value)
        self.cpu.emu_start(self.clock_proc,STOP,count=2000)

    def test_clock_waits_for_a_ready_renderer_owned_by_the_active_map(self):
        self.clock_record = b'I30C\x01\x01\xa5\x5a'
        self.empty_map = True
        self.renderer = RENDER
        self.region_available = True
        self.tick = 4500
        self.msg(0x113,0,0,preprocess=True)
        self.clock_request(self.tick)

        self.tick += 300
        self.msg(0x113,0,0,preprocess=True)
        self.assertFalse(self.created_fonts)

        self.renderer_parent = MAP
        self.tick += 300
        self.msg(0x113,0,0,preprocess=True)
        self.assertEqual(word(self.cpu,self.state),1)
        self.assertEqual(word(self.cpu,self.state+4),MAP)
        self.assertEqual(word(self.cpu,self.state+32),RENDER)

    def test_clock_received_while_hidden_home_is_closing_waits_for_stock_map(self):
        self.clock_record = b'I30C\x01\x01\xa5\x5a'
        self.tick = 4500
        self.msg(0x113,0,0,preprocess=True)
        self.active()
        self.foreground = RENDER
        self.clock_request(self.tick)
        self.tick += 300
        self.msg(0x113,0,0,preprocess=True)
        self.assertEqual(word(self.cpu,self.state),0)
        self.foreground = MAP
        self.map_bounds = self.region_available = True
        self.tick += 300
        self.msg(0x113,0,0,preprocess=True)
        self.assertEqual(word(self.cpu,self.state),1)

    def test_full_map_receives_right_contact_as_before(self):
        self.assertEqual(self.msg(0x201,610,235),(0xc65000,MAP,610))
        self.assertEqual(self.msg(0x202,610,235),(0xc65000,MAP,610))

    def test_open_home_waits_for_late_stock_av_without_reopening(self):
        self.active()
        for self.tick in (200, 499, 500, 700, 999):
            self.msg(0x113,0,0)
        self.assertEqual(self.av_mapping_attempts,1)

        self.av_mapping_available = True
        self.cpu.mem_write(STACK+0x314,pack('<I',0x661))
        for self.tick in (1000, 1500, 1900):
            self.msg(0x113,0,0)
        self.assertEqual(self.av_mapping_attempts,2)
        self.assertEqual(self.av_requests,[(0x661,0x8052,PANEL)])
        self.assertEqual(word(self.cpu,self.state),1)
        self.assertEqual(self.clock_windows,0)

    def test_region_allocation_failure_releases_home_and_keeps_full_map_input(self):
        self.map_bounds = True
        self.msg(0x201,54,86)
        self.msg(0x202,54,86)
        self.assertEqual(len(self.created_fonts),3)
        self.assertEqual(self.created_fonts,self.released_objects)
        self.assertEqual(self.destroyed_windows,[0x610])
        self.assertEqual(word(self.cpu,self.state),0)
        self.assertEqual(self.msg(0x202,610,235),(0xc65000,MAP,610))

    def test_right_gesture_stays_in_panel_until_release(self):
        self.active()
        self.assertEqual(self.msg(0x201,610,235,window=PANEL)[0],0xabdf4)
        self.assertEqual(self.msg(0x200,398,235)[0],0xabdf4)
        self.assertEqual(self.msg(0x202,398,235)[0],0xabdf4)

    def test_map_preview_contact_stays_out_of_stock_map(self):
        self.active()
        self.assertEqual(self.msg(0x201,399,235)[0],0xabdf4)
        # Drag across the split, cancelling the preview click before release.
        self.assertEqual(self.msg(0x200,410,235,window=PANEL)[0],0xabdf4)
        self.assertEqual(self.msg(0x202,410,235,window=PANEL)[0],0xabdf4)
        # Native stock input sees no down even on the last pixel of the preview.
        self.assertEqual(self.msg(0x201,399,235)[0],0xabdf4)

    def test_preview_tap_closes_home_before_stock_map_receives_input(self):
        self.active()
        self.assertEqual(self.msg(0x201,180,225)[0],0xabdf4)
        self.assertEqual(self.invalidations,[(PANEL,(0,394,400,480))])
        self.assertEqual(self.msg(0x202,180,225)[0],0xabdf4)
        self.assertEqual(self.invalidations,[(PANEL,(0,394,400,480)),(MAP,None)])
        self.assertEqual(word(self.cpu,self.state),0)
        self.assertEqual(self.msg(0x201,180,225)[0],0xc65000)

    def test_empty_preset_does_not_open_radio_or_take_touch(self):
        self.active()
        self.cpu.mem_write(self.state+24,pack('<I',0x810000 | 9450))
        self.cpu.mem_write(self.state+52,pack('<I',2))  # HOME_AV_CAN_OPEN
        self.assertEqual(self.msg(0x201,443,246,window=PANEL)[0],0xabdf4)
        self.assertEqual(word(self.cpu,self.state+28),0)
        self.assertEqual(self.msg(0x202,443,246,window=PANEL)[0],0xabdf4)
        self.assertEqual(self.invalidations,[])
        self.msg(0x201,500,200,window=PANEL)
        self.assertEqual(word(self.cpu,self.state+28),6)
        self.assertEqual(self.invalidations,[(PANEL,(414,78,788,231))])

    def test_switching_presets_refreshes_only_frequency_and_changed_slots(self):
        controls = 2 | (3 << 11)
        self.av_update(0x810000 | 9450 | (1 << 24),controls)
        self.invalidations.clear()
        self.av_update(0x810000 | 9950 | (1 << 25),controls)
        self.assertEqual(self.invalidations,[
            (PANEL,(428,98,778,231)),(PANEL,(432,234,482,278)),(PANEL,(489,234,539,278)),
        ])

    def test_disappearing_preset_cancels_press_and_refreshes_that_slot(self):
        sample = 0x810000 | 9450
        self.av_update(sample,2 | (1 << 11))
        self.msg(0x201,443,246,window=PANEL)
        self.assertEqual(word(self.cpu,self.state+28),10)
        self.invalidations.clear()
        self.av_update(sample,2)
        self.assertEqual(word(self.cpu,self.state+28),0)
        self.assertEqual(self.invalidations,[(PANEL,(432,234,482,278))])


    def test_preview_pan_does_not_open_the_map(self):
        self.active()
        self.assertEqual(self.msg(0x201,180,225)[0],0xabdf4)
        self.assertEqual(self.msg(0x200,230,227)[0],0xabdf4)
        self.assertEqual(self.msg(0x202,230,227)[0],0xabdf4)
        self.assertEqual(word(self.cpu,self.state),1)

    def test_preemption_waits_until_the_stock_map_is_foreground(self):
        self.active()
        self.foreground = PANEL + 1
        self.assertEqual(self.msg(0x201,720,420,window=PANEL)[0],0xabdf4)
        self.assertEqual(word(self.cpu,self.state),0)
        self.assertEqual(word(self.cpu,self.state+64),MAP)
        self.tick += 150
        self.assertEqual(self.msg(15,0,0,window=self.foreground,preprocess=True)[0],0xab520)
        self.assertEqual(word(self.cpu,self.state+64),MAP)
        self.foreground = MAP
        self.tick += 150
        self.assertEqual(self.msg(15,0,0,preprocess=True)[0],0xab520)
        self.assertEqual(word(self.cpu,self.state+64),0)

    def test_preemption_consumes_touch_already_targeted_at_the_underlying_map(self):
        self.active()
        self.camera = True
        self.foreground = PANEL + 1
        self.assertEqual(self.msg(0x201,220,253,window=MAP)[0],0xabdf4)
        self.assertEqual(word(self.cpu,self.state),0)
        self.assertEqual(word(self.cpu,self.state+64),MAP)

    def test_tpeg_hides_home_entry_while_the_stock_map_shot_is_still_active(self):
        self.map_bounds = True
        self.tick = 4500
        self.msg(15,0,0,preprocess=True)
        self.assertEqual(self.clock_windows,1)

        navigation = STACK + 0x40
        flags = 0x480000
        self.cpu.mem_write(0x4dd88c,pack('<I',navigation))
        self.cpu.mem_write(navigation+0x1c,pack('<I',flags))
        self.cpu.mem_write(flags+0x36ee4,pack('<I',1))
        self.tick += 350
        self.msg(15,0,0,preprocess=True)
        self.assertEqual(self.destroyed_windows,[0x610])
        self.msg(0x201,54,86)
        self.msg(0x202,54,86)
        self.assertEqual(word(self.cpu,self.state),0)
        self.assertEqual(self.clock_windows,1)

        self.cpu.mem_write(flags+0x36ee4,pack('<I',0))
        self.tick += 350
        self.msg(15,0,0,preprocess=True)
        self.assertEqual(self.clock_windows,2)

    def test_map_favourites_touch_is_scoped_to_the_live_map_and_display(self):
        self.cpu.mem_write(self.state+80,pack('<I',MAP))
        self.cpu.mem_write(self.state+88,pack('<I',self.tick))
        self.assertEqual(self.msg(0x201,53,32,preprocess=True,wparam=0x80000001)[0],0xab520)
        self.assertEqual(word(self.cpu,MESSAGE+8),1)
        self.camera = True
        self.assertEqual(self.msg(0x202,53,32,preprocess=True,wparam=0x80000000)[0],0xabdf4)
        self.assertEqual(word(self.cpu,self.state+80),0)

    def test_projection_preserves_stock_width_when_inactive(self):
        for active,width in ((0,800),(1,400),(0,800)):
            self.cpu.mem_write(self.state,pack('<I',active))
            self.cpu.reg_write(UC_ARM_REG_R0,0)
            self.cpu.reg_write(UC_ARM_REG_R1,0)
            self.cpu.reg_write(UC_ARM_REG_R2,800)
            self.cpu.reg_write(UC_ARM_REG_R3,480)
            self.cpu.reg_write(UC_ARM_REG_R6,480)
            self.cpu.emu_start(0x17ddfc,0,count=18)
            self.assertEqual(self.last,0x17de00)
            self.assertEqual(self.cpu.reg_read(UC_ARM_REG_R7),width)
            self.assertEqual(self.cpu.reg_read(UC_ARM_REG_R1),86 if active else 0)
            self.assertEqual(self.cpu.reg_read(UC_ARM_REG_R6),334 if active else 480)


@unittest.skipUnless(COMPILER and EXPORTS and (BASE/'APP.hdr').exists(),
                     'Requires sealed APP, GD13MY_HOME_CC and GD13MY_HOME_EXPORTS')
class NativeClockRowArmTests(unittest.TestCase):
    def test_native_clock_is_appended_once_after_the_last_other_row(self):
        stock = dict(app_files(*[(BASE / n).read_bytes() for n in ARCHIVE_NAMES]))[NAVI_EXE]
        pe = pefile.PE(data=patch_navigation(stock,Path(COMPILER),rom_exports(Path(EXPORTS)),native_clock=True))
        cpu = Uc(UC_ARCH_ARM,UC_MODE_ARM)
        cpu.mem_map(0x10000,pe.OPTIONAL_HEADER.SizeOfImage)
        for section in pe.sections:
            cpu.mem_write(0x10000+section.VirtualAddress,section.get_data())
        imports = dict(zip(API,pe.DIRECTORY_ENTRY_IMPORT[-1].imports,strict=True))
        cpu.mem_write(imports['OutputDebugStringW'].address,pack('<I',STOP))
        cpu.mem_write(0x7baa64,pack('<I',STACK+0x40))
        cpu.mem_write(STACK+0x4c,pack('<I',STACK+0x60))

        def mock_boundary(cpu,address,_size,_data):
            if address in (0x47c00,STOP+4):
                cpu.emu_stop()
            elif address in (STOP,0xb58ac):
                cpu.reg_write(UC_ARM_REG_R0,101 if address == 0xb58ac else 0)
                cpu.reg_write(UC_ARM_REG_PC,cpu.reg_read(UC_ARM_REG_LR))

        cpu.hook_add(UC_HOOK_CODE,mock_boundary)
        config = STACK+0x2000
        previous = config+0x7bc
        cpu.mem_write(config+0x40,pack('<I',3))
        cpu.mem_write(config+0xd28,pack('<I',previous))
        cpu.mem_write(config+0xeb8,pack('<I',1))
        cpu.mem_write(previous,pack('<18I',30,29,*([0xffffffff]*16)))
        for _ in range(2):
            cpu.reg_write(UC_ARM_REG_CPSR,0x10)
            cpu.reg_write(UC_ARM_REG_SP,STACK+0x1000)
            cpu.reg_write(UC_ARM_REG_R5,config)
            cpu.emu_start(0x47bfc,0,count=1000)
        self.assertEqual(word(cpu,config+0xeb8),2)
        self.assertEqual(word(cpu,config+0xd28),previous)
        self.assertEqual(word(cpu,config+0xd2c),config+0x2e80)
        self.assertEqual(cpu.mem_read(config+0x2e80,72),pack('<18I',32,33,*([0xffffffff]*16)))
        # The static initializer fills the stock checkbox callback before any UI opens.
        native_table=0x43acf8
        cpu.mem_write(native_table+0x230,pack('<I',0xf6a4c))
        cpu.mem_write(native_table+0x33c,pack('<I',0xffffffff))
        cpu.reg_write(UC_ARM_REG_LR,STOP+4)
        cpu.emu_start(0xf65a0,0,count=2000)
        extended=cpu.reg_read(UC_ARM_REG_R0)
        self.assertNotEqual(extended,0x301de0)
        self.assertEqual(word(cpu,extended),word(cpu,0x301de0))
        table=word(cpu,extended+4)
        self.assertEqual(cpu.mem_read(table,0x320),cpu.mem_read(native_table,0x320))
        self.assertEqual(cpu.mem_read(table+0x320,16),pack('<4I',0x111,0x41f,33,7))
        self.assertGreaterEqual(word(cpu,table+0x330),0xc67000)
        self.assertEqual(cpu.mem_read(table+0x340,32),cpu.mem_read(native_table+0x320,32))


@unittest.skipUnless(COMPILER and EXPORTS and (BASE/'APP.hdr').exists(),
                     'Requires sealed APP, GD13MY_HOME_CC and GD13MY_HOME_EXPORTS')
class AvBridgeArmTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        stock = dict(app_files(*[(BASE / n).read_bytes() for n in ARCHIVE_NAMES]))[AV_EXE]
        exports = rom_exports(Path(EXPORTS))
        cls.pe = pefile.PE(data=patch_av(stock, Path(COMPILER), exports))
        names = {v: k for k, v in exports.items()}
        cls.imports = {names[imp.ordinal]:imp.address
                       for imp in cls.pe.DIRECTORY_ENTRY_IMPORT[-1].imports}

    def setUp(self):
        self.cpu = cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
        cpu.mem_map(0x10000,self.pe.OPTIONAL_HEADER.SizeOfImage)
        for sec in self.pe.sections:
            cpu.mem_write(0x10000+sec.VirtualAddress,sec.get_data())
        cpu.mem_map(STOP,0x1000)
        cpu.mem_map(STACK,0x2000)
        cpu.mem_write(STACK+8,pack('<I',PANEL))
        self.fake = {}
        self.source = 0x81
        self.band = 0x81
        self.published = []
        self.seek = []
        self.waits = 0
        self.tick = 500
        self.drive = 0
        self.ipod_connection = 0
        self.ipod_status_received = 0
        self.ipod_playback = 0
        self.ipod_toggle = 0
        self.ipod_seek = []
        self.usb_status = 0
        self.dmb_signal = 0
        self.usb_toggle = 0
        self.usb_title = False
        self.usb_seek = []
        self.presets = []
        self.clock_enabled = False
        self.testing_clock = False
        self.camera = self.projecting = False
        self.stale_home = False
        self.av_foreground = False
        self.clock_posts = []
        self.display_requests = []
        self.routes = {
            'GetModuleHandleW':lambda:0x600,
            'GetProcAddressW':self.get_symbol,
            'GetTickCount':lambda:self.tick,
            'CreateFileMappingW':lambda:0x601,
            'MapViewOfFile':lambda:STACK,
            'CloseHandle':lambda:1,
            'FindWindowW':self.find_window,
            'GetForegroundWindow':lambda:0x623,
            'GetWindowThreadProcessId':self.window_process,
            'PostMessageW':self.post,
            'lSystemGetCurDevID':lambda:self.source,
            'lRadioGetBand':lambda:self.band,
            'lRadioGetRadioStatusData':lambda:STACK+0x100,
            'lRadioGetPresetPointer':lambda:STACK+0x200,
            'lRadioSeekDown':lambda:self.seek.append(-1) or 0,
            'lRadioSeekUp':lambda:self.seek.append(1) or 0,
            'lRadioPresetRead':lambda:self.presets.append(self.cpu.reg_read(UC_ARM_REG_R0)) or 0,
            'lSystemRequestDispChange':lambda:self.display_requests.append(
                self.cpu.reg_read(UC_ARM_REG_R0)) or 0,
            'lSystemGetDriveState':lambda:self.drive,
            'lIPODGetConnectStatus':lambda:self.ipod_connection,
            'lIPODGetIsStatusReceived':lambda:self.ipod_status_received,
            'lIPODGetPlayStatus':lambda:self.ipod_playback,
            'lIPODGetTitle':lambda:STACK+0x300,
            'lIPODPlay':self.toggle_ipod,
            'lIPODPrev':lambda:self.ipod_seek.append(-1) or 0,
            'lIPODNext':lambda:self.ipod_seek.append(1) or 0,
            'lUSBmmGetPlayStatus':lambda:self.usb_status,
            'lUSBmmPause':self.toggle_usb,
            'lUSBmmGetCurFileInfo':self.usb_file_info,
            'lUSBmmPrev':lambda:self.skip_usb(-1),
            'lUSBmmNext':lambda:self.skip_usb(1),
            'lAuxGetFlagConnect':lambda:0,
            'lTDMBGetSignalStatus':lambda:self.dmb_signal,
            'InterlockedExchange':self.exchange,
            'CreateEventW':lambda:0x50,
            'GetLastError':lambda:183,
            'RegisterClassW':self.register_listener,
            'CreateWindowExW':lambda:0x610,
            'WaitForSingleObject':self.stock_latch,
        }
        for i, name in enumerate(self.routes,1):
            stub = STOP + 4*i
            self.fake[name] = stub
            if name in self.imports:
                cpu.mem_write(self.imports[name],pack('<I',stub))
        self.stubs = {addr:name for name,addr in self.fake.items()}
        cpu.hook_add(UC_HOOK_CODE,self.call_stub)

    def get_symbol(self):
        address = self.cpu.reg_read(UC_ARM_REG_R1)
        name = self.cpu.mem_read(address,64).decode('utf-16le').split(chr(0),1)[0]
        return self.fake[name]

    def register_listener(self):
        cls = self.cpu.reg_read(UC_ARM_REG_R0)
        self.listener_proc = word(self.cpu,cls+4)
        return 1

    def find_window(self):
        address = self.cpu.reg_read(UC_ARM_REG_R0)
        name = self.cpu.mem_read(address,100).decode('utf-16le',errors='replace').split(chr(0),1)[0]
        if name == 'I30.GD13MY.Home.Clock.1':
            return 0x620 if self.clock_enabled else 0
        if name == 'I30.GD13MY.NavigationProjection.1':
            return 0x621 if self.projecting else 0
        return 0 if self.testing_clock and not self.stale_home else PANEL

    def window_process(self):
        window = self.cpu.reg_read(UC_ARM_REG_R0)
        pid = 2 if window == 0x610 or (window == 0x623 and self.av_foreground) else 1
        self.cpu.mem_write(self.cpu.reg_read(UC_ARM_REG_R1),pack('<I',pid))
        return 1

    def exchange(self):
        address = self.cpu.reg_read(UC_ARM_REG_R0)
        prior = word(self.cpu,address)
        self.cpu.mem_write(address,pack('<I',self.cpu.reg_read(UC_ARM_REG_R1)))
        return prior

    def stock_latch(self):
        self.waits += 1
        return 0 if self.waits % 2 or self.camera else 258

    def toggle_ipod(self):
        self.ipod_toggle += 1
        return 0

    def toggle_usb(self):
        self.usb_toggle += 1
        return 0

    def usb_file_info(self):
        if not self.usb_title:
            return 0xffffffff
        file = self.cpu.reg_read(UC_ARM_REG_R0)
        self.cpu.mem_write(file,pack('<6I',2000,STACK+0x300,0,0,0,0))
        return 0

    def skip_usb(self,direction):
        args = self.cpu.reg_read(UC_ARM_REG_R0),self.cpu.reg_read(UC_ARM_REG_R1)
        self.usb_seek.append((direction,args))
        return 0

    def command(self, owner, tick, command, context=None):
        if context is None:
            context = (word(self.cpu,STACK) & 0x00ff0000) | (word(self.cpu,STACK+4) & 0x700)
        self.cpu.mem_write(STACK+8,pack('<III',owner,tick,command))
        self.cpu.mem_write(STACK+156,pack('<I',context))

    def post(self):
        if self.cpu.reg_read(UC_ARM_REG_R1) == 0x8053:
            self.assertEqual(self.cpu.reg_read(UC_ARM_REG_R0),0x620)
            self.clock_posts.append(self.cpu.reg_read(UC_ARM_REG_R2))
            return 1
        self.assertEqual(self.cpu.reg_read(UC_ARM_REG_R0),PANEL)
        self.assertEqual(self.cpu.reg_read(UC_ARM_REG_R1),0x8051)
        self.published.append(self.cpu.reg_read(UC_ARM_REG_R2))
        return 1

    def call_stub(self,cpu,pc,size,args):
        if pc in (0x24f28,0x25f50,STOP):
            self.stop_pc = pc
            cpu.emu_stop()
        elif pc in self.stubs:
            cpu.reg_write(UC_ARM_REG_R0,self.routes[self.stubs[pc]]())
            cpu.reg_write(UC_ARM_REG_PC,cpu.reg_read(UC_ARM_REG_LR))

    def sample(self,freq,presets):
        self.cpu.mem_write(STACK+0x100,pack('<I',freq))
        self.cpu.mem_write(STACK+0x200,pack('<6I',*presets))
        self.cpu.reg_write(UC_ARM_REG_SP,STACK+0x1000)
        self.cpu.reg_write(UC_ARM_REG_R8,41)
        self.cpu.emu_start(0x25f4c,0,count=6000)
        self.assertEqual(self.cpu.reg_read(UC_ARM_REG_R0),41)
        return word(self.cpu,STACK)

    def wake_listener(self, owner):
        for reg,value in ((UC_ARM_REG_R0,0x610),(UC_ARM_REG_R1,0x8052),(UC_ARM_REG_R2,owner),
                          (UC_ARM_REG_R3,0),(UC_ARM_REG_LR,STOP),(UC_ARM_REG_SP,STACK+0x1000)):
            self.cpu.reg_write(reg,value)
        self.cpu.emu_start(self.listener_proc,0,count=6000)

    def clock(self, packet=b'\xe0\x02\x75\x01'):
        self.testing_clock = True
        self.cpu.mem_write(STACK+8,pack('<I',0))
        self.cpu.mem_write(STACK+0x500,packet)
        self.cpu.reg_write(UC_ARM_REG_R5,STACK+0x500)
        self.cpu.reg_write(UC_ARM_REG_SP,STACK+0x1000)
        self.cpu.emu_start(0x24f24,0,count=6000)
        return self.stop_pc

    def test_stock_clock_default_and_held_packets_fall_through(self):
        self.assertEqual(self.clock(),0x24f28)
        self.assertEqual(self.cpu.reg_read(UC_ARM_REG_R3),0x9f6bc)
        self.clock_enabled = True
        self.assertEqual(self.clock(b'\xe0\x02\x75\x02'),0x24f28)
        self.assertEqual(self.clock_posts,[])

    def test_opt_in_clock_uses_stock_display_request_once_and_respects_preemption(self):
        self.clock_enabled = True
        self.assertEqual(self.clock(),0x25f50)
        self.tick += 200
        self.assertEqual(self.clock(),0x25f50)
        self.tick += 400
        self.camera = True
        self.assertEqual(self.clock(),0x25f50)
        self.camera = False
        self.projecting = True
        self.assertEqual(self.clock(),0x25f50)
        self.assertEqual(self.clock_posts,[500])
        self.assertEqual(self.display_requests,[2])

    def test_clock_with_an_existing_home_window_requires_av_foreground_ownership(self):
        self.sample(9450,[0,0,0,0,0,0])
        self.clock_enabled = self.stale_home = True
        self.assertEqual(self.clock(),0x25f50)
        self.assertEqual(self.clock_posts,[])
        self.av_foreground = True
        self.assertEqual(self.clock(),0x25f50)
        self.assertEqual(self.clock_posts,[500])
        self.assertEqual(self.display_requests,[2])

    def test_broadcasts_actual_changed_radio_and_clears_on_source_switch(self):
        expected = (0x81<<16) | (1<<24) | 9450
        self.assertEqual(self.sample(9450,[9450,9670,0,0,0,0]),expected)
        self.assertEqual(self.sample(9450,[9450,9670,0,0,0,0]),expected)
        self.assertEqual(self.published,[expected])
        self.source = 0x71
        self.band = 0x71
        am = (0x71<<16) | (2<<24) | 999
        self.assertEqual(self.sample(999,[810,999,0,0,0,0]),am)
        self.source = 0xa5
        self.assertEqual(self.sample(999,[810,999,0,0,0,0]),0)
        self.assertEqual(self.published,[expected,am,0])

    def test_seek_runs_once_for_current_home_and_expires_on_preemption(self):
        self.sample(9450,[9450,0,0,0,0,0])
        # ABI between the two CE applications: owner, timestamp, command.
        self.command(PANEL,500,2)
        self.sample(9450,[9450,0,0,0,0,0])
        self.sample(9450,[9450,0,0,0,0,0])
        self.assertEqual(self.seek,[1])
        self.command(PANEL+1,500,1)
        self.sample(9450,[9450,0,0,0,0,0])
        self.assertEqual(self.seek,[1])

    def test_preset_only_reads_an_available_slot_for_the_original_band(self):
        self.sample(9450,[9450,9670,0,0,0,0])
        self.command(PANEL,500,6)
        self.wake_listener(PANEL)
        self.command(PANEL,500,7)
        self.wake_listener(PANEL)
        self.command(PANEL,500,5)
        self.band = self.source = 0x71
        self.sample(999,[999,0,0,0,0,0])
        self.assertEqual(self.presets,[1])

    def test_listening_window_drains_only_its_current_home_request(self):
        self.sample(9450,[9450,0,0,0,0,0])
        self.command(PANEL,500,2)
        self.wake_listener(PANEL+1)
        self.assertEqual(self.seek,[])
        self.wake_listener(PANEL)
        self.wake_listener(PANEL)
        self.assertEqual(self.seek,[1])

    def test_seek_rejects_expired_request_and_driving(self):
        self.sample(9450,[9450,0,0,0,0,0])
        self.tick = 2500
        self.command(PANEL,500,1)
        self.sample(9450,[9450,0,0,0,0,0])
        self.drive = 1
        self.command(PANEL,2500,1)
        self.sample(9450,[9450,0,0,0,0,0])
        self.assertEqual(self.seek,[])

    def test_ipod_skip_reads_the_native_connected_state(self):
        self.source = 0xa5
        self.sample(0,[0]*6)
        self.assertEqual(word(self.cpu,STACK+4),0x30a)
        self.command(PANEL,500,2)
        self.sample(0,[0]*6)
        self.assertEqual(self.ipod_seek,[])
        self.ipod_connection = 2
        self.command(PANEL,500,2)
        self.sample(0,[0]*6)
        self.assertEqual(word(self.cpu,STACK+4),0x307)
        self.assertEqual(self.ipod_seek,[1])
        self.assertEqual(self.seek,[])

    def test_dmb_reports_known_signal_without_enabling_media_transport(self):
        self.source = 0xb8
        for signal,flags in ((0,8),(1,4),(2,4),(3,8),(4,0)):
            with self.subTest(signal=signal):
                self.dmb_signal = signal
                self.sample(0,[0]*6)
                self.assertEqual(word(self.cpu,STACK+4),0x102 | flags)

    def test_connected_ipod_publishes_bounded_title_and_uses_its_play_pause(self):
        self.source = 0xa5
        self.ipod_connection = 2
        self.ipod_status_received = 1
        self.ipod_playback = 1
        self.cpu.mem_write(STACK+0x300, ('곡' * 80 + '\0').encode('utf-16le'))
        self.sample(0,[0]*6)
        self.assertEqual(word(self.cpu,STACK+4),0x337)
        title = self.cpu.mem_read(STACK+28,128).decode('utf-16le')
        self.assertEqual(title, '곡'*63+'\0')
        self.command(PANEL,500,4)
        self.wake_listener(PANEL)
        self.wake_listener(PANEL)
        self.assertEqual(self.ipod_toggle,1)
        self.command(PANEL,500,4)
        self.source = 0x81
        self.sample(9450,[0]*6)
        self.assertEqual(self.ipod_toggle,1)
        self.assertEqual(self.cpu.mem_read(STACK+28,2), b'\0\0')

    def test_usb_toggle_is_available_only_during_stock_playback_or_pause(self):
        self.source = 0xa1
        self.sample(0,[0]*6)
        self.assertEqual(word(self.cpu,STACK+4),0x202)
        self.command(PANEL,500,4)
        self.wake_listener(PANEL)
        self.assertEqual(self.usb_toggle,0)
        self.usb_status = 2
        self.sample(0,[0]*6)
        self.assertEqual(word(self.cpu,STACK+4),0x237)
        self.command(PANEL,500,4)
        self.wake_listener(PANEL)
        self.assertEqual(self.usb_toggle,1)

    def test_usb_status_uses_recent_stock_observations_and_preserves_comparison(self):
        self.source = 0xa1
        self.sample(0,[0]*6)
        self.cpu.mem_write(STACK+0x65c,pack('<I',15))
        self.cpu.reg_write(UC_ARM_REG_R4,STACK+0x600)
        for status,flags in ((0,8),(2,1 << 17),(3,1 << 18),(15,1 << 19),(1,0),(16,0)):
            with self.subTest(status=status):
                self.cpu.reg_write(UC_ARM_REG_CPSR,0x10)
                self.cpu.reg_write(UC_ARM_REG_SP,STACK+0x1000)
                self.cpu.reg_write(UC_ARM_REG_R0,status)
                self.cpu.emu_start(0x6aee0,0x6aee8,count=2000)
                self.assertEqual(self.cpu.reg_read(UC_ARM_REG_R0),status)
                self.assertEqual(self.cpu.reg_read(UC_ARM_REG_R3),15)
                self.assertEqual(bool(self.cpu.reg_read(UC_ARM_REG_CPSR) & (1 << 30)),status==15)
                self.sample(0,[0]*6)
                self.assertEqual(word(self.cpu,STACK+4),0x202 | flags)
        self.cpu.reg_write(UC_ARM_REG_CPSR,0x10)
        self.cpu.reg_write(UC_ARM_REG_SP,STACK+0x1000)
        self.cpu.reg_write(UC_ARM_REG_R4,STACK+0x600)
        self.cpu.reg_write(UC_ARM_REG_R0,3)
        self.cpu.emu_start(0x6aee0,0x6aee8,count=2000)
        self.tick += 2001
        self.sample(0,[0]*6)
        self.assertEqual(word(self.cpu,STACK+4),0x202)

    def test_usb_uses_stock_current_file_and_skip_arguments_then_clears_on_detach(self):
        self.source = 0xa1
        self.usb_status = 3
        self.usb_title = True
        self.cpu.mem_write(STACK+0x300, 'USB 실제 곡\0'.encode('utf-16le'))
        self.sample(0,[0]*6)
        self.assertTrue(self.cpu.mem_read(STACK+28,128).decode('utf-16le').startswith('USB 실제 곡\0'))
        for direction in (1,2):
            self.command(PANEL,500,direction)
            self.wake_listener(PANEL)
        self.assertEqual(self.usb_seek,[(-1,(1,0)),(1,(1,0))])
        self.command(PANEL,500,2)
        self.usb_status = 0
        self.usb_title = False
        self.wake_listener(PANEL)
        self.assertEqual(self.usb_seek,[(-1,(1,0)),(1,(1,0))])
        self.assertEqual(self.cpu.mem_read(STACK+28,2),b'\0\0')
