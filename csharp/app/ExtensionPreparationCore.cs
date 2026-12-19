using System;
using System.Threading;
using System.Threading.Tasks;

namespace AgentLoopBridge
{
    public sealed class ExtensionPreparationCore
    {
        private readonly object _gate = new object();
        private Func<string, CancellationToken, Task> _provider;
        private CancellationTokenSource _lifetime = new CancellationTokenSource();
        public bool Registered { get { lock (_gate) return _provider != null; } }

        public IDisposable Register(Func<string, CancellationToken, Task> provider)
        {
            if (provider == null) throw new ArgumentNullException(nameof(provider));
            lock (_gate)
            {
                if (_provider != null) throw new InvalidOperationException("聊天准备接口已有扩展注册");
                _provider = provider;
                return new Registration(this, provider);
            }
        }

        public void Invalidate()
        {
            CancellationTokenSource previous;
            lock (_gate) { previous = _lifetime; _lifetime = new CancellationTokenSource(); }
            previous.Cancel();
            previous.Dispose();
        }

        public async Task Prepare(string unitId, CancellationToken cancel)
        {
            Func<string, CancellationToken, Task> provider;
            CancellationTokenSource linked;
            lock (_gate)
            {
                provider = _provider;
                if (provider == null || string.IsNullOrWhiteSpace(unitId)) return;
                linked = CancellationTokenSource.CreateLinkedTokenSource(cancel, _lifetime.Token);
            }
            using (linked)
            {
                linked.Token.ThrowIfCancellationRequested();
                var work = provider(unitId, linked.Token);
                if (work == null) throw new InvalidOperationException("聊天准备接口未返回任务");
                var stopped = new TaskCompletionSource<bool>(TaskCreationOptions.RunContinuationsAsynchronously);
                using (linked.Token.Register(() => stopped.TrySetResult(true)))
                {
                    if (await Task.WhenAny(work, stopped.Task).ConfigureAwait(false) != work)
                    {
                        // 有缺陷的扩展忽略取消时，关窗仍须及时返回，并观察其后续异常。
                        _ = work.ContinueWith(t => { var ignored = t.Exception; }, TaskContinuationOptions.OnlyOnFaulted);
                        linked.Token.ThrowIfCancellationRequested();
                    }
                    await work.ConfigureAwait(false);
                    linked.Token.ThrowIfCancellationRequested();
                }
            }
        }

        private sealed class Registration : IDisposable
        {
            private ExtensionPreparationCore _owner;
            private readonly Func<string, CancellationToken, Task> _provider;
            public Registration(ExtensionPreparationCore owner, Func<string, CancellationToken, Task> provider)
            { _owner = owner; _provider = provider; }
            public void Dispose()
            {
                var owner = Interlocked.Exchange(ref _owner, null);
                if (owner == null) return;
                CancellationTokenSource previous = null;
                lock (owner._gate)
                {
                    if (owner._provider != _provider) return;
                    owner._provider = null;
                    previous = owner._lifetime;
                    owner._lifetime = new CancellationTokenSource();
                }
                previous.Cancel(); previous.Dispose();
            }
        }
    }
}
