package com.zdain.daytrader

import android.graphics.Color
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.BackHandler
import androidx.activity.compose.setContent
import androidx.activity.SystemBarStyle
import androidx.activity.enableEdgeToEdge
import androidx.activity.viewModels
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.NavigationBarItemDefaults
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.lifecycle.repeatOnLifecycle
import com.zdain.daytrader.ui.DashboardScreen
import com.zdain.daytrader.ui.DetailFallback
import com.zdain.daytrader.ui.DetailScreen
import com.zdain.daytrader.ui.DayTraderTheme
import com.zdain.daytrader.ui.HistoryScreen
import com.zdain.daytrader.ui.SettingsDialog

class MainActivity : ComponentActivity() {
    private val viewModel: AgentViewModel by viewModels()

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge(
            statusBarStyle = SystemBarStyle.dark(Color.TRANSPARENT),
            navigationBarStyle = SystemBarStyle.dark(Color.TRANSPARENT),
        )
        setContent {
            DayTraderTheme {
                AppRoot(viewModel)
            }
        }
    }
}

@androidx.compose.runtime.Composable
private fun AppRoot(viewModel: AgentViewModel) {
    val ui by viewModel.ui.collectAsStateWithLifecycle()
    val lifecycleOwner = LocalLifecycleOwner.current
    var tab by remember { mutableStateOf(0) }
    var showSettings by remember { mutableStateOf(false) }
    val snackbar = remember { SnackbarHostState() }

    LaunchedEffect(lifecycleOwner) {
        lifecycleOwner.repeatOnLifecycle(Lifecycle.State.STARTED) { viewModel.pollState() }
    }
    val detailSymbol = ui.detailSymbol
    LaunchedEffect(lifecycleOwner, detailSymbol, ui.settings) {
        if (detailSymbol != null) {
            lifecycleOwner.repeatOnLifecycle(Lifecycle.State.STARTED) { viewModel.pollDetail(detailSymbol) }
        }
    }
    BackHandler(enabled = detailSymbol != null) { viewModel.closeDetail() }

    // Refresh history when the tab opens, and whenever new history-worthy events arrive.
    val newestHistoryEvent = ui.state?.feed?.firstOrNull { it.kind != "analyzing" && it.kind != "info" }?.id
    LaunchedEffect(tab, newestHistoryEvent, ui.settings) {
        if (tab == 1) viewModel.loadHistory(reset = true)
    }
    LaunchedEffect(ui.message) {
        ui.message?.let {
            snackbar.showSnackbar(it)
            viewModel.messageShown()
        }
    }

    Scaffold(
        containerColor = MaterialTheme.colorScheme.background,
        snackbarHost = { SnackbarHost(snackbar) },
        topBar = {
            Row(
                Modifier.fillMaxWidth().statusBarsPadding().padding(start = 20.dp, end = 8.dp, top = 8.dp),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically,
            ) {
                if (detailSymbol != null) {
                    TextButton(onClick = viewModel::closeDetail) { Text("‹ Back", fontSize = 17.sp) }
                } else {
                    Text(if (tab == 0) "Day Trader" else "History", fontSize = 24.sp, fontWeight = FontWeight.Bold)
                }
                TextButton(onClick = { showSettings = true }) { Text("Server") }
            }
        },
        bottomBar = {
            val navColors = NavigationBarItemDefaults.colors(
                indicatorColor = MaterialTheme.colorScheme.primary.copy(alpha = 0.2f),
                selectedIconColor = MaterialTheme.colorScheme.primary,
                selectedTextColor = MaterialTheme.colorScheme.primary,
            )
            NavigationBar(containerColor = MaterialTheme.colorScheme.surface) {
                NavigationBarItem(
                    selected = tab == 0,
                    onClick = { tab = 0; viewModel.closeDetail() },
                    icon = { Text("◉") },
                    label = { Text("Live") },
                    colors = navColors,
                )
                NavigationBarItem(
                    selected = tab == 1,
                    onClick = { tab = 1; viewModel.closeDetail() },
                    icon = { Text("☰") },
                    label = { Text("History") },
                    colors = navColors,
                )
            }
        },
    ) { padding ->
        if (detailSymbol != null) {
            DetailScreen(
                symbol = detailSymbol,
                detail = ui.detail,
                error = ui.detailError,
                fallback = DetailFallback(
                    position = ui.state?.positions?.firstOrNull { it.symbol == detailSymbol },
                    candidate = ui.state?.candidates?.firstOrNull { it.symbol == detailSymbol },
                ),
                modifier = Modifier.padding(padding),
            )
        } else if (tab == 0) {
            DashboardScreen(
                ui = ui,
                onStart = viewModel::start,
                onStop = viewModel::stop,
                onOpenSymbol = viewModel::openDetail,
                modifier = Modifier.padding(padding),
            )
        } else {
            HistoryScreen(
                ui = ui,
                onFilter = viewModel::setFilter,
                onLoadMore = { viewModel.loadHistory(reset = false) },
                onOpenSymbol = viewModel::openDetail,
                modifier = Modifier.padding(padding),
            )
        }
    }

    if (showSettings) {
        SettingsDialog(
            current = ui.settings,
            onSave = { viewModel.saveSettings(it); showSettings = false },
            onDismiss = { showSettings = false },
        )
    }
}
