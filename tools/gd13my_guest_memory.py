"""Sample the free-page counters in the .061 WinCE kernel used by the bench."""

from struct import unpack_from

from gd13my_arm import translate


def sample_free_pages(run):
    mapping = translate(run.cpu, 0xffffcb00)
    if mapping is None or not run.contains_ram(mapping.physical, 20):
        return {}
    _, page_size, _, _, free_pages = unpack_from('<5I', run.cpu.mem_read(mapping.physical, 20))
    if page_size != 4096 or free_pages > 256 * 1024 * 1024 // page_size:
        return {}
    return {'guest_page_bytes': page_size, 'guest_free_pages': free_pages,
            'guest_available_bytes': page_size * free_pages}
