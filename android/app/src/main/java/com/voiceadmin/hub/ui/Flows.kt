package com.voiceadmin.hub.ui

import androidx.compose.runtime.Composable
import androidx.compose.runtime.State
import androidx.compose.runtime.collectAsState
import kotlinx.coroutines.flow.StateFlow

/** Gọn hơn khi dùng ở nhiều chỗ: thu thập StateFlow thành State của Compose. */
@Composable
fun <T> StateFlow<T>.collectAsStateCompat(): State<T> = collectAsState()
