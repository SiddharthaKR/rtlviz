"""Indexed register arrays from normalized P2 memory-port IR."""
from .regmap import merge


def annotate_indexed(d, entry, bits):
    dynamic = [b for b in bits if not isinstance(b, str)]
    for memory in d.m.get('memories', []):
        for read in memory['ports']:
            if read['kind'] != 'read' or dynamic != read['data_bits']:
                continue
            index = read['address_bits']
            entry['name'] = memory['id']
            metadata = dict(signal=d.names.text(index), count=memory.get('depth'),
                            index_cardinality=1 << len(index), address_bits=list(index),
                            provenance='IR memory read address; no array entries or connectivity synthesized')
            for bus in d.addresses:
                if index and all(not isinstance(bit, str) and bit in bus['bits'] for bit in index):
                    positions = [bus['indices'][bus['bits'].index(bit)] for bit in index]
                    if positions == list(range(positions[0], positions[0]+len(positions))):
                        metadata.update(address_bus=bus['name'], lsb=positions[0], msb=positions[-1])
                        break
            entry['indexed_by'] = metadata
            entry['inference'] = 'Indexed register array from memory-port IR; offsets share the explicitly recorded index bits.'
            saved = dict(d.assumptions)
            try:
                for write in memory['ports']:
                    if write['kind'] != 'write':
                        continue
                    d.assumptions = saved
                    candidates = list(d.branches(write['data_bits']))
                    for data, terms, evidence in candidates:
                        fields = d.data_fields(data)
                        if not fields or fields[2] != entry['width']:
                            continue
                        known = merge(saved, terms)
                        if known is None:
                            continue
                        d.assumptions = known
                        combined = dict(terms)
                        for bit in dict.fromkeys(write['enable_bits']):
                            combined = merge(combined, d.condition([bit], 1))
                        address = d.address(combined) if combined is not None else None
                        if not address or (address[1], address[2]) != (entry['offset'], entry['address_mask']):
                            continue
                        if not any(combined.get(b[0]) == 1 for _, b in d.strobes):
                            continue
                        known = merge(saved, combined)
                        if known is None:
                            continue
                        d.assumptions = known
                        if not any(actual == index for actual, _, _ in d.branches(write['address_bits'], combined)):
                            continue
                        entry.update(access='R/W', fields=fields[1], read_fields=entry['fields'],
                                     write_conditions=[dict(signal=d.names.text([b]), value=v) for b, v in combined.items()])
                        entry['evidence'] = sorted(set(entry['evidence']) | {write['cell'], read['cell']} | set(evidence))
            finally:
                d.assumptions = saved
            return
