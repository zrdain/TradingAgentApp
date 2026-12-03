package com.zdain.daytrader

import android.app.Application
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import com.zdain.daytrader.data.AgentApi
import com.zdain.daytrader.data.AgentApiException
import com.zdain.daytrader.data.AgentEvent
import com.zdain.daytrader.data.AgentState
import com.zdain.daytrader.data.ServerSettings
import com.zdain.daytrader.data.SettingsStore
import com.zdain.daytrader.data.SymbolDetail
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch

enum class HistoryFilter(val label: String, val kinds: Set<String>, val emptyText: String) {
    All("All", setOf("buy", "sell", "approved", "denied"), "No history yet"),
    Bought("Bought", setOf("buy"), "No bought history yet"),
    Sold("Sold", setOf("sell"), "No sold history yet"),
    Analyzed("Analyzed", setOf("approved", "denied"), "No analyzed history yet"),
    Screening("Screening history", setOf("approved"), "No approved symbols from screening yet"),
}

data class UiState(
    val settings: ServerSettings = ServerSettings(),
    val state: AgentState? = null,
    val connectionError: String? = null,
    val busy: Boolean = false,
    val message: String? = null,
    val filter: HistoryFilter = HistoryFilter.All,
    val history: List<AgentEvent> = emptyList(),
    val historyLoading: Boolean = false,
    val historyHasMore: Boolean = false,
    /** Symbol whose details screen is open, or null. */
    val detailSymbol: String? = null,
    val detail: SymbolDetail? = null,
    val detailError: String? = null,
)

class AgentViewModel(app: Application) : AndroidViewModel(app) {
    private val store = SettingsStore(app)
    private val _ui = MutableStateFlow(UiState(settings = store.load()))
    val ui: StateFlow<UiState> = _ui.asStateFlow()

    private var historyJob: Job? = null
    private val api = AgentApi { _ui.value.settings }

    /** Polls the server while the UI is visible; cancelled by the caller's lifecycle. */
    suspend fun pollState() {
        while (true) {
            try {
                val state = api.state()
                _ui.update { it.copy(state = state, connectionError = null) }
            } catch (e: AgentApiException) {
                _ui.update { it.copy(connectionError = e.message) }
            }
            delay(POLL_MS)
        }
    }

    fun start() = control { api.start() }

    fun stop(flatten: Boolean) = control { api.stop(flatten) }

    private fun control(call: suspend () -> Unit) {
        if (_ui.value.busy) return
        _ui.update { it.copy(busy = true) }
        viewModelScope.launch {
            try {
                call()
                api.state().let { s -> _ui.update { it.copy(state = s, connectionError = null) } }
            } catch (e: AgentApiException) {
                _ui.update { it.copy(message = e.message) }
            }
            _ui.update { it.copy(busy = false) }
        }
    }

    fun saveSettings(settings: ServerSettings) {
        store.save(settings)
        _ui.update { it.copy(settings = settings, connectionError = null) }
    }

    fun setFilter(filter: HistoryFilter) {
        _ui.update { it.copy(filter = filter) }
        loadHistory(reset = true)
    }

    fun loadHistory(reset: Boolean) {
        val current = _ui.value
        if (!reset && current.historyLoading) return
        historyJob?.cancel()
        _ui.update { it.copy(historyLoading = true) }
        historyJob = viewModelScope.launch {
            try {
                val before = if (reset) null else current.history.lastOrNull()?.id
                val page = api.history(current.filter.kinds, PAGE_SIZE, before)
                _ui.update {
                    it.copy(
                        history = if (reset) page else it.history + page,
                        historyHasMore = page.size == PAGE_SIZE,
                    )
                }
            } catch (e: AgentApiException) {
                _ui.update { it.copy(message = e.message) }
            } finally {
                _ui.update { it.copy(historyLoading = false) }
            }
        }
    }

    fun messageShown() = _ui.update { it.copy(message = null) }

    fun openDetail(symbol: String) {
        if (symbol.isBlank()) return
        _ui.update {
            // Keep the previous data only when reopening the same symbol.
            it.copy(
                detailSymbol = symbol,
                detail = it.detail?.takeIf { d -> d.symbol == symbol },
                detailError = null,
            )
        }
    }

    fun closeDetail() = _ui.update { it.copy(detailSymbol = null, detail = null, detailError = null) }

    /** Refreshes the open details screen while it is visible; cancelled by the caller. */
    suspend fun pollDetail(symbol: String) {
        while (true) {
            try {
                val detail = api.symbol(symbol)
                _ui.update { if (it.detailSymbol == symbol) it.copy(detail = detail, detailError = null) else it }
            } catch (e: AgentApiException) {
                _ui.update { if (it.detailSymbol == symbol) it.copy(detailError = e.message) else it }
            }
            delay(DETAIL_POLL_MS)
        }
    }

    private companion object {
        const val POLL_MS = 1000L
        const val DETAIL_POLL_MS = 5000L
        const val PAGE_SIZE = 200
    }
}
