"""Sample .061 WinCE free pages and the root filesystem's RAM store."""

from struct import unpack_from

from gd13my_arm import translate


def sample_free_pages(run):
    mapping = translate(run.cpu, 0xffffcb00)
    if mapping is None or mapping.physical is None or not run.contains_ram(mapping.physical, 20):
        return {}
    _, page_size, _, _, free_pages = unpack_from('<5I', run.cpu.mem_read(mapping.physical, 20))
    if page_size != 4096 or free_pages > 256 * 1024 * 1024 // page_size:
        return {}
    return {'guest_page_bytes': page_size, 'guest_free_pages': free_pages,
            'guest_available_bytes': page_size * free_pages}


def sample_root_store(run):
    # filesys.dll RVA 0x75a4 reads these fields for its root DiskFreeSpace
    # response. The public result reserves the first 0x6000 bytes on both.
    mapping = translate(run.cpu, 0xc012f8bc)
    if mapping is None or mapping.physical is None or not run.contains_ram(mapping.physical, 8):
        return {}
    raw_free, raw_total = unpack_from('<2I', run.cpu.mem_read(mapping.physical, 8))
    if not 0x6000 < raw_total <= 256 * 1024 * 1024 or raw_free > raw_total:
        return {}
    free = max(0, raw_free - 0x6000)
    total = raw_total - 0x6000
    return {'root_store_total_bytes': total, 'root_store_free_bytes': free,
            'root_store_used_bytes': total - free}
