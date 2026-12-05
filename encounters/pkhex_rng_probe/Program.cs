using System.Text.Json;
using PKHeX.Core;

if (args.Length != 1)
    throw new ArgumentException("output path required");
ulong[] seeds = [0, 1, 2, 3, 0x12345678, uint.MaxValue, 0x100000000, ulong.MaxValue,
    0x8000000000000000, 0x61C8864680B583EB, 0xC3910C8D016B07D6];
var all = seeds.Concat(Enumerable.Range(1, 21).Select(i => unchecked((ulong)i * 0x123456789ABCDEFUL))).ToArray();
uint[] bounds = [0, 0, 6, 32, 2, 253, 25, 129, 128, 1, uint.MaxValue, 0x80000001];
var records = new List<object>();
foreach (var seed in all)
{
    var rng = new Xoroshiro128Plus8b(seed);
    var initial = rng.GetState();
    var steps = new List<object>();
    for (int i = 0; i < 64; i++)
    {
        uint bound = bounds[i % bounds.Length];
        uint value = bound == 0 ? rng.NextUInt() : rng.NextUInt(bound);
        var state = rng.GetState();
        steps.Add(new { bound, value, state = new[] { state.s0.ToString("x16"), state.s1.ToString("x16") } });
    }
    records.Add(new { seed = seed.ToString("x16"), initial = new[] { initial.s0.ToString("x16"), initial.s1.ToString("x16") }, steps });
}
using var stream = new FileStream(args[0], FileMode.CreateNew);
JsonSerializer.Serialize(stream, records);
Console.WriteLine($"Actual PKHeX RNG source: {records.Count} seed vectors, {records.Count * 64} steps");
